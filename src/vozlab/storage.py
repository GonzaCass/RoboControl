from __future__ import annotations

from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import tempfile
import zipfile

from .models import Device, Snapshot, Sound, VozLabError, clean_label, digest


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def default_data_dir() -> Path:
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "VozLab"
    if os.sys.platform == "darwin":
        return Path.home() / "Library/Application Support/VozLab"
    return Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share"))) / "vozlab"


def atomic_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".vozlab-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


class Store:
    def __init__(self, root: Path | None = None):
        self.root = root or default_data_dir()
        self.root.mkdir(parents=True, exist_ok=True)
        try:
            self.references = json.loads((Path(__file__).parent / "assets/references.json").read_text("utf-8"))
        except FileNotFoundError:
            self.references = {"sounds": {}}

    def preference(self, name: str, default=None):
        try:
            return json.loads((self.root / "preferences.json").read_text("utf-8")).get(name, default)
        except (FileNotFoundError, ValueError):
            return default

    def set_preference(self, name: str, value) -> None:
        path = self.root / "preferences.json"
        values = {}
        if path.exists():
            try:
                values = json.loads(path.read_text("utf-8"))
            except ValueError:
                pass
        values[name] = value
        atomic_bytes(path, json.dumps(values).encode())

    def folder(self, device: Device) -> Path:
        path = self.root / "devices" / device.identity
        path.mkdir(parents=True, exist_ok=True)
        return path

    def state(self, device: Device) -> dict:
        path = self.folder(device) / "state.json"
        if path.exists():
            try:
                return json.loads(path.read_text("utf-8"))
            except (ValueError, OSError) as exc:
                raise VozLabError("No se pudo leer el registro local. Conserva la carpeta de backups.") from exc
        return {"schema_version": 1, "original": {}, "labels": {}, "history": [], "snapshots": []}

    def save_state(self, device: Device, state: dict) -> None:
        atomic_bytes(self.folder(device) / "state.json", json.dumps(state, ensure_ascii=False, indent=2).encode())

    def put_blob(self, device: Device, data: bytes) -> str:
        sha = digest(data)
        path = self.folder(device) / "blobs" / sha
        if not path.exists():
            atomic_bytes(path, data)
        if digest(path.read_bytes()) != sha:
            raise VozLabError("Falló la verificación del backup local. No se modificó la aspiradora.")
        return sha

    def blob(self, device: Device, sha: str) -> bytes:
        if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
            raise VozLabError("Referencia de backup inválida.")
        try:
            data = (self.folder(device) / "blobs" / sha).read_bytes()
        except OSError as exc:
            raise VozLabError("Falta un archivo del backup. No se puede restaurar este sonido.") from exc
        if digest(data) != sha:
            raise VozLabError("El backup está dañado: la huella del audio no coincide.")
        return data

    def label(self, device: Device, name: str) -> str:
        custom = self.state(device)["labels"].get(name)
        if custom:
            return custom
        if device.profile == "gadnic-ac701":
            reference = self.references.get("sounds", {}).get(name)
            if reference:
                return reference["label"]
        if device.profile == "gadnic-z1300":
            from .catalogues import z1300_catalogue
            reference = z1300_catalogue()["sounds"].get(name)
            if reference:
                return reference["label"]
        return "Sin referencia · escucha y agrega una"

    def set_label(self, device: Device, name: str, label: str) -> None:
        state = self.state(device)
        state["labels"][name] = clean_label(label)
        self.save_state(device, state)

    def backup(self, snapshot: Snapshot) -> dict:
        state = self.state(snapshot.device)
        if self.has_original(snapshot):
            for name in snapshot.sounds:
                self.original(snapshot.device, name)  # verify the protected copy
            return {"created_at": state.get("original_created_at"), "entries": state["original"]}
        first = not state["original"]
        entries = {}
        for name, sound in snapshot.sounds.items():
            entries[name] = {"sha256": self.put_blob(snapshot.device, sound.data), "mode": sound.mode}
        # Never overwrite an original, including after several replacements.
        for name, entry in entries.items():
            state["original"].setdefault(name, entry)
        if first:
            state["original_created_at"] = now()
        state["snapshots"].append({"created_at": now(), "entries": entries})
        state["history"].append({"at": now(), "action": "backup", "detail": f"{len(entries)} sonidos", "status": "ok"})
        self.save_state(snapshot.device, state)
        return state["snapshots"][-1]

    def has_original(self, snapshot: Snapshot, names: list[str] | None = None) -> bool:
        original = self.state(snapshot.device)["original"]
        return bool(original) and all(n in original for n in (names or snapshot.sounds))

    def original(self, device: Device, name: str) -> Sound:
        entry = self.state(device)["original"].get(name)
        if not entry:
            raise VozLabError("Este sonido todavía no tiene una copia original.")
        return Sound(name, self.blob(device, entry["sha256"]), entry["mode"])

    def modified(self, snapshot: Snapshot, name: str) -> bool:
        entry = self.state(snapshot.device)["original"].get(name)
        return bool(entry and entry["sha256"] != snapshot.sounds[name].hash)

    def record(self, device: Device, action: str, detail: str, status="ok", **extra) -> None:
        state = self.state(device)
        state["history"].append({"at": now(), "action": action, "detail": detail, "status": status, **extra})
        self.save_state(device, state)

    def export_backup(self, device: Device, destination: Path, *, original=True) -> None:
        state = self.state(device)
        entries = state["original"] if original else state["snapshots"][-1]["entries"]
        if not entries:
            raise VozLabError("Primero crea un backup.")
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            manifest = {"kind": "vozlab-backup", "schema_version": 1, "created_at": now(),
                        "profile": device.profile, "directory": device.directory, "files": []}
            for i, (name, entry) in enumerate(entries.items()):
                path = f"audio/{i:04d}" + Path(name).suffix.lower()
                archive.writestr(path, self.blob(device, entry["sha256"]))
                manifest["files"].append({"target": name, "file": path, **entry})
            archive.writestr("backup.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        atomic_bytes(destination, buffer.getvalue())
