from __future__ import annotations

from dataclasses import dataclass
import io
import json
from pathlib import Path, PurePosixPath
import stat
import zipfile

from .models import Sound, VozLabError, clean_label, digest, inspect_wav, valid_filename
from .storage import atomic_bytes

MAX_PACK = 128 * 1024 * 1024
MAX_SOUND = 12 * 1024 * 1024
MAX_FILES = 1000


@dataclass(frozen=True)
class PackEntry:
    target: str
    data: bytes
    label: str = ""


@dataclass(frozen=True)
class VoicePack:
    name: str
    entries: list[PackEntry]
    models: list[str]


def _safe_path(name: str) -> bool:
    parts = PurePosixPath(name).parts
    return bool(parts) and not name.startswith("/") and not any(p in (".", "..") for p in parts) and not any(c in name for c in "\\:\x00\r\n")


def read_pack(path: Path) -> VoicePack:
    if not path.is_file() or path.stat().st_size > MAX_PACK:
        raise VozLabError("El pack debe ser un ZIP de hasta 128 MB.")
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_FILES + 4 or sum(i.file_size for i in infos) > MAX_PACK:
                raise VozLabError("El contenido descomprimido del pack es demasiado grande.")
            paths = [i.filename for i in infos]
            if len({p.casefold() for p in paths}) != len(paths):
                raise VozLabError("El ZIP contiene rutas repetidas.")
            for entry in infos:
                if not _safe_path(entry.filename) or stat.S_ISLNK(entry.external_attr >> 16) or entry.flag_bits & 1:
                    raise VozLabError("El ZIP contiene rutas, enlaces o archivos cifrados no admitidos.")
            manifest_info = archive.getinfo("manifest.json")
            if manifest_info.file_size > 512 * 1024:
                raise VozLabError("El manifiesto del pack es demasiado grande.")
            manifest = json.loads(archive.read(manifest_info))
            if not isinstance(manifest, dict) or manifest.get("schema_version") != 1 or manifest.get("kind") != "vozlab-voice-pack":
                raise VozLabError("Este ZIP no es un pack VozLab v1. Consulta el formato de packs.")
            entries = manifest.get("files")
            if not isinstance(entries, list) or not 1 <= len(entries) <= MAX_FILES:
                raise VozLabError("El pack debe tener entre 1 y 1000 sonidos.")
            targets = set()
            result = []
            for entry in entries:
                target = valid_filename(entry["target"])
                file = entry["file"]
                if target.casefold() in targets or not target.lower().endswith(".wav"):
                    raise VozLabError("Los destinos deben ser WAV y no pueden repetirse.")
                targets.add(target.casefold())
                if not _safe_path(file) or not file.startswith("audio/"):
                    raise VozLabError("Los audios del pack deben estar dentro de audio/.")
                info = archive.getinfo(file)
                if info.file_size > MAX_SOUND:
                    raise VozLabError("Un sonido del pack supera el tamaño máximo.")
                data = archive.read(info)
                if digest(data) != entry.get("sha256"):
                    raise VozLabError("El pack está dañado: una huella SHA-256 no coincide.")
                audio = inspect_wav(data, max_duration=30)
                if audio.format.width != 2:
                    raise VozLabError("Los packs deben usar WAV PCM de 16 bits.")
                label = clean_label(entry["label"]) if entry.get("label") else ""
                result.append(PackEntry(target, data, label))
            models = manifest.get("compatible_models", [])
            if not isinstance(models, list) or not all(isinstance(m, str) for m in models):
                raise VozLabError("Lista de modelos del pack inválida.")
            return VoicePack(clean_label(manifest.get("name", "Pack sin nombre")), result, models)
    except VozLabError:
        raise
    except (zipfile.BadZipFile, KeyError, TypeError, ValueError, OSError, RuntimeError) as exc:
        raise VozLabError("No se pudo leer el pack. Debe contener manifest.json y los audios indicados.") from exc


def write_pack(destination: Path, name: str, sounds: list[Sound], labels: dict[str, str], model: str) -> None:
    if not sounds:
        raise VozLabError("Selecciona al menos un sonido para exportar.")
    manifest = {"schema_version": 1, "kind": "vozlab-voice-pack", "name": clean_label(name),
                "compatible_models": [model], "files": []}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for i, sound in enumerate(sounds):
            valid_filename(sound.name)
            inspect_wav(sound.data, max_duration=30)
            path = f"audio/{i:04d}.wav"
            archive.writestr(path, sound.data)
            manifest["files"].append({"target": sound.name, "file": path,
                                      "label": labels.get(sound.name, ""), "sha256": sound.hash})
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    atomic_bytes(destination, buffer.getvalue())
