from pathlib import Path
import os
from PyInstaller.utils.hooks import collect_all

root = Path(SPECPATH)
ff_datas, ff_binaries, ff_hidden = collect_all("imageio_ffmpeg")
a = Analysis(
    [str(root / "run.py")], pathex=[str(root / "src")],
    binaries=ff_binaries,
    datas=ff_datas + [(str(root / "src/vozlab/assets"), "vozlab/assets")],
    hiddenimports=ff_hidden,
    excludes=["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
              "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtQml", "PySide6.QtQuick",
              "tkinter", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="RoboControl", debug=False,
          bootloader_ignore_signals=False, strip=False, upx=False, console=False,
          icon=str(root / "src/vozlab/assets/vozlab.ico"))
installed_exe = root / "dist/RoboControl/RoboControl.exe"
if os.name == "nt" and installed_exe.is_file():
    try:
        # Request write access without writing, before COLLECT clears the folder.
        # Windows rejects this while the executable is mapped by a running app.
        with installed_exe.open("r+b"):
            pass
    except PermissionError as exc:
        raise RuntimeError("Cierra RoboControl antes de actualizarlo. No se reemplazó la carpeta instalada.") from exc
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="RoboControl")
