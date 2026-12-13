"""Index user packs beside the executable without loading their audio upfront."""
from dataclasses import dataclass
import json
from pathlib import Path
import sys
import zipfile

from .models import VozLabError, clean_label
from .packs import MAX_PACK, MAX_FILES


def voicepacks_directory() -> Path:
    base = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
    return base / "voicepacks"


@dataclass(frozen=True)
class PackListing:
    path: Path
    name: str
    count: int = 0
    error: str = ""


def index_voicepacks(folder: Path) -> list[PackListing]:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        paths = sorted((p for p in folder.iterdir() if p.is_file() and not p.is_symlink()
                        and p.suffix.lower() == ".zip"), key=lambda p: p.name.casefold())
    except OSError as exc:
        raise VozLabError("No se pudo abrir la carpeta voicepacks.") from exc
    if len(paths) > 200:
        raise VozLabError("La carpeta voicepacks admite hasta 200 packs.")
    result = []
    for path in paths:
        try:
            if path.stat().st_size > MAX_PACK:
                raise ValueError("El ZIP supera los 128 MB.")
            with zipfile.ZipFile(path) as archive:
                if len(archive.infolist()) > MAX_FILES + 4:
                    raise ValueError("Demasiados archivos en el ZIP.")
                info = archive.getinfo("manifest.json")
                if info.file_size > 512 * 1024:
                    raise ValueError("El manifiesto es demasiado grande.")
                data = json.loads(archive.read(info))
            if not isinstance(data, dict) or data.get("kind") != "vozlab-voice-pack" or data.get("schema_version") != 1:
                raise ValueError("No es un pack VozLab v1.")
            files = data.get("files")
            if not isinstance(files, list) or not 1 <= len(files) <= MAX_FILES:
                raise ValueError("El pack no tiene una lista de audios válida.")
            result.append(PackListing(path, clean_label(data.get("name", path.stem)), len(files)))
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, zipfile.BadZipFile, VozLabError) as exc:
            result.append(PackListing(path, path.name, error=str(exc)))
    return result
