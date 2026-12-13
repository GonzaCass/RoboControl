"""Package the app and an allowlisted source tree, never the workspace packs."""
from pathlib import Path
import argparse
import hashlib
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.3.0"
output = ROOT / "release"
output.mkdir(exist_ok=True)
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--app-dir", type=Path, default=ROOT / "dist/RoboControl")
app = parser.parse_args().app_dir.resolve()
if not (app / "RoboControl.exe").is_file():
    raise SystemExit("Build RoboControl.spec first.")
shutil.copytree(ROOT / "docs", app / "docs", dirs_exist_ok=True)
for name in ("README.md", "LICENSE", "THIRD_PARTY.md", "SECURITY.md", "CHANGELOG.md", "requirements-build-lock.txt"):
    shutil.copy2(ROOT / name, app / name)
(app / "INICIO.txt").write_text(
    "RoboControl 0.2.0\n\n"
    "Abre RoboControl.exe. Conserva la carpeta _internal junto al ejecutable.\n"
    "No necesitas instalar Python.\n\n"
    "1. Busca el robot en la red o escribe la IP que muestra su app.\n"
    "2. Conecta por SSH y reconoce su huella la primera vez.\n"
    "3. Desde Mapa y Limpieza puedes iniciar limpiezas, ver el mapa LiDAR, enviar a un punto o usar el control manual (D-Pad).\n"
    "4. Desde Voces y Audio haz un backup antes de reemplazar sonidos.\n\n"
    "Recordar conexion: reconecta al ultimo equipo al abrir y tras un corte.\n"
    "Voicepacks: copia tus *.vozlab.zip a voicepacks, junto al ejecutable.\n\n"
    "El tema oscuro es el predeterminado. Puedes cambiarlo al tema claro desde el encabezado.\n"
    "La distribucion publica no incluye grabaciones ni packs de personajes.\n",
    encoding="utf-8",
)

binary = output / f"RoboControl-{VERSION}-Windows-x64.zip"
with zipfile.ZipFile(binary, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
    for path in sorted(app.rglob("*")):
        if path.is_file():
            # User recordings never enter the public binary distribution.
            if path.relative_to(app).parts[0] == "voicepacks":
                continue
            archive.write(path, "RoboControl/" + path.relative_to(app).as_posix())
    archive.writestr(
        "RoboControl/voicepacks/LEEME.txt",
        "Coloca tus packs *.vozlab.zip en esta carpeta.\n"
        "En RoboControl abre Packs de Voces y pulsa Actualizar.\n"
        "La distribucion publica no incluye voces.\n",
    )

allowed_files = [".gitattributes", ".gitignore", "LICENSE", "README.md", "SECURITY.md", "THIRD_PARTY.md",
                 "CHANGELOG.md", "VozLab.spec", "RoboControl.spec", "pyproject.toml", "requirements-build-lock.txt", "run.py"]
sources = [ROOT / name for name in allowed_files if (ROOT / name).is_file()]
for directory in ("src", "tests", "docs", "tools", ".github"):
    sources.extend(p for p in (ROOT / directory).rglob("*")
                   if p.is_file() and "__pycache__" not in p.parts
                   and not any(part.endswith((".egg-info", ".dist-info")) for part in p.parts)
                   and p.suffix not in (".pyc", ".pyo"))
source = output / f"RoboControl-{VERSION}-source.zip"
with zipfile.ZipFile(source, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
    for path in sorted(sources):
        relative = path.relative_to(ROOT)
        assert path.suffix.lower() not in (".wav", ".mp3", ".ogg", ".pth", ".index", ".pem", ".zip")
        archive.write(path, "robocontrol/" + relative.as_posix())

hashes = []
for path in (binary, source):
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    hashes.append(sha + "  " + path.name)
    print(path.name, f"{path.stat().st_size / 1024 / 1024:.1f} MB", sha)
(output / "SHA256SUMS.txt").write_text("\n".join(hashes) + "\n", encoding="utf-8")
