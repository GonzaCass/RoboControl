from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import io
import re
import wave


class VozLabError(Exception):
    """An actionable, user-facing failure."""


class BackupRequired(VozLabError):
    pass


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def valid_filename(name: str) -> str:
    if not name or name in (".", "..") or len(name.encode("utf-8")) > 240:
        raise VozLabError("Nombre de archivo vacío o demasiado largo.")
    if any(c in name for c in '/\\\x00\r\n:') or any(ord(c) < 32 for c in name):
        raise VozLabError("El nombre debe ser un archivo, sin rutas ni caracteres de control.")
    return name


def valid_remote_dir(path: str) -> str:
    path = path.rstrip("/")
    if not path.startswith("/") or len(path.split("/")) < 3:
        raise VozLabError("Indica la carpeta absoluta de voces, por ejemplo /usr/local/voice.")
    if any(c in path for c in '\x00\r\n') or any(p in (".", "..") for p in path.split("/")):
        raise VozLabError("La carpeta de voces contiene una ruta no válida.")
    if path.split("/")[1] in {"dev", "proc", "sys", "etc", "root", "bin", "sbin"}:
        raise VozLabError("Esa carpeta no es una biblioteca de voces compatible.")
    return path


@dataclass(frozen=True)
class AudioFormat:
    rate: int
    channels: int
    width: int

    @property
    def description(self) -> str:
        channel = "mono" if self.channels == 1 else f"{self.channels} canales"
        return f"WAV · {self.rate:,} Hz · {self.width * 8} bits · {channel}".replace(",", ".")


@dataclass(frozen=True)
class AudioInfo:
    format: AudioFormat
    duration: float
    frames: int


def inspect_wav(data: bytes, *, max_duration: float = 120) -> AudioInfo:
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            fmt = AudioFormat(w.getframerate(), w.getnchannels(), w.getsampwidth())
            frames = w.getnframes()
            if w.getcomptype() != "NONE" or fmt.width not in (1, 2, 3, 4):
                raise ValueError("codec")
            if fmt.rate < 4000 or fmt.rate > 192000 or fmt.channels not in (1, 2):
                raise ValueError("format")
            payload = w.readframes(frames)
            if len(payload) != frames * fmt.channels * fmt.width:
                raise ValueError("truncated")
            duration = frames / fmt.rate
            if duration <= 0 or duration > max_duration:
                raise ValueError("duration")
            return AudioInfo(fmt, duration, frames)
    except (wave.Error, EOFError, ValueError, ZeroDivisionError) as exc:
        raise VozLabError("El archivo no es un WAV PCM válido, está incompleto o dura demasiado.") from exc


@dataclass(frozen=True)
class Sound:
    name: str
    data: bytes
    mode: int = 0o755

    @property
    def hash(self) -> str:
        return digest(self.data)

    @property
    def info(self) -> AudioInfo | None:
        if not self.name.lower().endswith(".wav"):
            return None
        try:
            return inspect_wav(self.data)
        except VozLabError:
            return None


@dataclass(frozen=True)
class Device:
    host: str
    fingerprint: str
    directory: str
    profile: str = "gadnic-ac701"
    demo: bool = False
    hardware_id: str = ""

    @property
    def identity(self) -> str:
        # IP changes do not disconnect a robot from its original backups.
        return digest((self.fingerprint + "\n" + self.hardware_id + "\n" + self.directory).encode())[:32]

    @property
    def title(self) -> str:
        from .profiles import PROFILES
        profile = PROFILES.get(self.profile)
        return profile.name if profile else "Modelo experimental"


@dataclass
class Snapshot:
    device: Device
    sounds: dict[str, Sound]


@dataclass(frozen=True)
class Candidate:
    host: str
    note: str
    mac: str = ""
    device_id: str = ""
    product_key: str = ""
    protocol: str = ""
    banner: str = ""
    name: str = ""
    confidence: int = 0
    profile: str = ""

    @property
    def description(self):
        lines = [self.host + (" · " + self.name if self.name else ""), self.note]
        if self.mac:
            lines.append("MAC: " + self.mac)
        if self.device_id:
            lines.append("ID Tuya: " + self.device_id)
        if self.product_key:
            lines.append("Producto: " + self.product_key)
        if self.protocol:
            lines.append("Protocolo Tuya: " + self.protocol)
        if self.banner:
            lines.append(self.banner)
        return "\n".join(lines)


def clean_label(value: str) -> str:
    value = re.sub(r"[\x00-\x1f]", " ", value).strip()
    if not value or len(value) > 160:
        raise VozLabError("La referencia debe tener entre 1 y 160 caracteres.")
    return value
