from __future__ import annotations

from pathlib import Path
import subprocess
import tempfile

import imageio_ffmpeg

from .models import AudioFormat, VozLabError, inspect_wav

MAX_INPUT = 40 * 1024 * 1024
MAX_DURATION = 30
DEFAULT_GAIN_DB = 12


def convert_audio(source: Path, target: AudioFormat, gain_db: int = 0) -> bytes:
    if type(gain_db) is not int or not 0 <= gain_db <= 12:
        raise VozLabError("El aumento de volumen debe estar entre 0 y 12 dB.")
    if not source.is_file() or source.stat().st_size > MAX_INPUT:
        raise VozLabError("Selecciona un archivo de audio de hasta 40 MB.")
    if target.width != 2:
        raise VozLabError("Esta versión solo reemplaza voces WAV PCM de 16 bits.")
    try:
        with tempfile.TemporaryDirectory(prefix="vozlab-audio-") as directory:
            output = Path(directory) / "converted.wav"
            flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            result = subprocess.run(
                [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-nostdin", "-y", "-i", str(source),
                 "-t", "31", "-map_metadata", "-1", "-vn", "-af", f"volume={gain_db}dB,alimiter=limit=0.89:level=false",
                 "-ar", str(target.rate), "-ac", str(target.channels), "-c:a", "pcm_s16le", str(output)],
                capture_output=True, timeout=40, creationflags=flags,
            )
            if result.returncode or not output.exists():
                raise VozLabError("No se pudo abrir ese audio. Prueba con WAV, MP3, OGG o FLAC.")
            data = output.read_bytes()
            info = inspect_wav(data)
            if info.duration > MAX_DURATION:
                raise VozLabError("El sonido dura más de 30 segundos. Recórtalo antes de reemplazarlo.")
            if info.format != target:
                raise VozLabError("No se pudo convertir el audio al formato de la aspiradora.")
            return data
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise VozLabError("La conversión no terminó. Comprueba que FFmpeg esté disponible.") from exc


def boost_audio(data: bytes, gain_db: int) -> bytes:
    info = inspect_wav(data, max_duration=30)
    with tempfile.TemporaryDirectory(prefix="vozlab-level-") as directory:
        source = Path(directory) / "source.wav"
        source.write_bytes(data)
        return convert_audio(source, info.format, gain_db)
