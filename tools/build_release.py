"""Build RoboControl.exe in dist/RoboControl, preserving the user's adjacent voicepacks."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
folder = ROOT / "dist/RoboControl/voicepacks"
legacy_folder = ROOT / "dist/VozLab/voicepacks"
temporary = Path(tempfile.mkdtemp(prefix="robocontrol-preserve-packs-"))
saved = temporary / "voicepacks"
restored = False
try:
    source_packs = folder if folder.is_dir() else (legacy_folder if legacy_folder.is_dir() else None)
    if source_packs is not None:
        shutil.copytree(source_packs, saved, symlinks=True)
    spec_path = ROOT / "RoboControl.spec" if (ROOT / "RoboControl.spec").is_file() else ROOT / "VozLab.spec"
    try:
        subprocess.run([sys.executable, "-m", "PyInstaller", str(spec_path), "--noconfirm"], cwd=ROOT, check=True)
    finally:
        if saved.exists():
            try:
                shutil.copytree(saved, folder, dirs_exist_ok=True, symlinks=True)
            except OSError:
                print("No se pudo restaurar voicepacks. La copia se conserva en:", saved, file=sys.stderr)
                raise
        restored = True
finally:
    if restored or not saved.exists():
        if temporary.resolve().parent != Path(tempfile.gettempdir()).resolve():
            raise RuntimeError("Unexpected temporary folder")
        shutil.rmtree(temporary)
folder.mkdir(parents=True, exist_ok=True)
(folder / "LEEME.txt").write_text(
    "Copia aquí tus packs de voces (*.vozlab.zip).\n"
    "En RoboControl abre Packs de Voces y pulsa Actualizar.\n"
    "Puedes escuchar los audios sin conectar una aspiradora.\n"
    "Probar en robot reproduce un audio temporal; no instala el pack.\n"
    "Cargar en aspiradora muestra los destinos y conserva tu backup.\n",
    encoding="utf-8",
)
executable = ROOT / "dist/RoboControl/RoboControl.exe"
if not executable.is_file() or executable.stat().st_size < 100000:
    raise RuntimeError("La compilación no dejó RoboControl.exe en dist/RoboControl. Revisa el resultado antes de distribuir.")
print("Ejecutable verificado:", executable)
