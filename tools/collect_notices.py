from importlib import metadata
import argparse
from pathlib import Path
import shutil
import subprocess

import imageio_ffmpeg

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description="Collect dependency license notices")
parser.add_argument("--app-dir", type=Path, default=ROOT / "dist/RoboControl")
destination = parser.parse_args().app_dir.resolve() / "THIRD_PARTY_LICENSES"
destination.mkdir(parents=True, exist_ok=True)
for distribution in metadata.distributions():
    name = distribution.metadata["Name"]
    # Record license texts, never credentials or arbitrary project files.
    for file in distribution.files or []:
        path = str(file).replace("\\", "/")
        if ".dist-info/" not in path or not any(word in path.lower() for word in ("license", "copying", "notice")):
            continue
        source = Path(distribution.locate_file(file))
        if source.is_file():
            target = destination / name / source.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
for argument, filename in (("-L", "FFMPEG-LICENSE.txt"), ("-version", "FFMPEG-VERSION.txt")):
    result = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), argument], capture_output=True, text=True, check=True)
    (destination / filename).write_text(result.stdout + result.stderr, encoding="utf-8")
for filename in ("LICENSE", "THIRD_PARTY.md", "README.md"):
    shutil.copy2(ROOT / filename, destination.parent / filename)
(destination / "SOURCES.txt").write_text(
    "Qt/PySide: https://code.qt.io/ and https://download.qt.io/\n"
    "FFmpeg: https://ffmpeg.org/download.html (exact version recorded in FFMPEG-VERSION.txt)\n"
    "FFmpeg wheel build recipes: https://github.com/imageio/imageio-ffmpeg\n"
    "Python dependencies: https://pypi.org/ (exact versions in requirements-build-lock.txt)\n", encoding="utf-8")
print("License notices saved:", destination)
