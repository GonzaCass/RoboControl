from __future__ import annotations

import argparse
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from .storage import Store
from .ui import MainWindow


def main():
    parser = argparse.ArgumentParser(description="RoboControl · Gestión y control local para aspiradoras robot")
    parser.add_argument("--demo", action="store_true", help="Tonos y mapa generados, sin conectar a un robot")
    parser.add_argument("--data-dir", type=Path, help="Carpeta local de datos alternativa")
    parser.add_argument("--smoke-test", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("RoboControl")
    app.setOrganizationName("RoboControl")
    app.setStyle("Fusion")
    store = Store(args.data_dir)
    lock = QLockFile(str(store.root / "vozlab.lock"))
    lock.setStaleLockTime(30000)
    if not lock.tryLock(50):
        QMessageBox.information(None, "RoboControl ya está abierto", "Usa la ventana que ya está abierta para no realizar dos operaciones al mismo tiempo.")
        return
    handler = RotatingFileHandler(store.root / "vozlab.log", maxBytes=512000, backupCount=2, encoding="utf-8")
    logging.basicConfig(level=logging.WARNING, handlers=[handler])
    window = MainWindow(store, demo=args.demo or args.smoke_test)
    window.show()
    if args.smoke_test:
        def check_bundle():
            import json
            from .audio import convert_audio
            from .demo import tone
            from .models import AudioFormat, inspect_wav
            from .storage import atomic_bytes
            try:
                source = store.root / "smoke-input.wav"
                source.write_bytes(tone(1))
                converted = convert_audio(source, AudioFormat(16000, 1, 2))
                assert inspect_wav(converted).format.rate == 16000
                assert window.sounds.rowCount() == 84
                assert window.theme == "dark"
                from .audio import DEFAULT_GAIN_DB
                assert DEFAULT_GAIN_DB == 12
                assert window.selected_name == "开始清扫.wav"
                from .display_protocol import display_crc
                assert display_crc(b"123456789") == 0x5A747C2B
                from .catalogues import z1300_catalogue
                from .legacy_remote import _PublicKey
                import asyncssh
                options = asyncssh.SSHClientConnectionOptions(server_host_key_algs="+ssh-rsa")
                assert "ssh-rsa" in options.server_host_key_algs
                assert _PublicKey(asyncssh.generate_private_key("ssh-rsa", key_size=2048)).get_name() == "ssh-rsa"
                assert len(z1300_catalogue()["sounds"]) == 63
                from .session import protect
                if sys.platform == "win32":
                    assert protect(protect(b"vozlab-smoke"), decrypt=True) == b"vozlab-smoke"
                report = {"ok": True, "demo_sounds": 84, "theme": window.theme, "bundled_ffmpeg": True,
                          "legacy_ssh": True, "z1300_catalogue": 63, "connection_memory": True,
                          "default_gain_db": DEFAULT_GAIN_DB, "common_sounds_first": True,
                          "display_protocol_8086": True}
                atomic_bytes(store.root / "smoke-test.json", json.dumps(report).encode())
                app.exit(0)
            except Exception as exc:
                atomic_bytes(store.root / "smoke-test.json", json.dumps({"ok": False, "error": str(exc)}).encode())
                app.exit(2)
        QTimer.singleShot(150, check_bundle)
    result = app.exec()
    lock.unlock()
    sys.exit(result)
