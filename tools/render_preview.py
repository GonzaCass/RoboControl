"""Render demo-only screenshots; never connect to a robot or include voices."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
import struct
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from PySide6.QtWidgets import QApplication, QLabel
from PySide6.QtGui import QFontDatabase, QFont
from PySide6.QtCore import QByteArray, QBuffer, QIODevice
from vozlab.storage import Store
from vozlab.ui import MainWindow, PackBrowserDialog, app_icon
from vozlab.packs import write_pack
from vozlab.models import Sound
from vozlab.demo import tone

app = QApplication([])
app.setStyle("Fusion")
# Windows offscreen rendering does not enumerate OS fonts automatically.
for path in ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/msyh.ttc"):
    if Path(path).exists():
        QFontDatabase.addApplicationFont(path)
app.setFont(QFont("Segoe UI", 10))
with tempfile.TemporaryDirectory() as directory:
    packs = Path(directory) / "voicepacks"
    packs.mkdir()
    for i, name in enumerate(("Sonidos de ejemplo", "Avisos suaves")):
        write_pack(packs / f"example-{i}.vozlab.zip", name,
                   [Sound("充电中.wav", tone(i + 1)), Sound("开始清扫.wav", tone(i + 5))],
                   {"充电中.wav": "Cargando batería", "开始清扫.wav": "Iniciando limpieza"}, "gadnic-ac701")
    window = MainWindow(Store(Path(directory)), demo=True, pack_directory=packs)
    window.show(); app.processEvents()
    target = ROOT / "docs/screenshots"
    target.mkdir(parents=True, exist_ok=True)
    window.grab().save(str(target / "library.png"))
    window.show_page(3); app.processEvents()
    window._on_map_target_selected(42, 66, 655, 514)
    window.lidar_map.target_rel = (42, 66); window.lidar_map.update(); app.processEvents()
    window.grab().save(str(target / "map-control.png"))
    window.toggle_theme(); app.processEvents()
    window.grab().save(str(target / "map-control-light.png"))
    window.toggle_theme(); app.processEvents()
    window.show_page(4); app.processEvents()
    window.grab().save(str(target / "maintenance.png"))
    window.show_page(0); app.processEvents()
    browser = PackBrowserDialog(window)
    browser.show()
    deadline = time.monotonic() + 10
    while browser.busy or any(job.isRunning() for job in browser.jobs):
        if time.monotonic() > deadline: raise RuntimeError("Pack preview timed out")
        app.processEvents(); time.sleep(.01)
    app.processEvents()
    browser.findChild(QLabel, "PackFolderPath").setText("RoboControl / voicepacks")
    browser.grab().save(str(target / "voicepacks.png"))
    browser.close(); app.processEvents()
    window.resize(1060, 750); app.processEvents()
    window.grab().save(str(target / "library-small.png"))
    window.grab().save(str(target / "replacement-small.png"))
    window.resize(1400, 900); app.processEvents()
    window.disconnect(); app.processEvents()
    window.grab().save(str(target / "connect.png"))
    window.resize(1100, 780); app.processEvents()
    window.grab().save(str(target / "connect-small.png"))
    window.profile.setCurrentIndex(window.profile.findData("gadnic-z1300")); app.processEvents()
    window.grab().save(str(target / "connect-z1300.png"))
    window.close()
pixmap = app_icon().pixmap(256, 256)
buffer = QByteArray(); device = QBuffer(buffer)
device.open(QIODevice.OpenModeFlag.WriteOnly); pixmap.save(device, "PNG")
data = bytes(buffer)
width = pixmap.width() % 256; height = pixmap.height() % 256
header = struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", width, height, 0, 0, 1, 32, len(data), 22)
(ROOT / "src/vozlab/assets/vozlab.ico").write_bytes(header + data)
print("Demo screenshots and app icon rendered.")
