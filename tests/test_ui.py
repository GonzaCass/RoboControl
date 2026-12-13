import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
import time

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtGui import QFontDatabase, QFont
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QPushButton, QDialog, QListWidget, QScrollArea

from vozlab.demo import tone
from vozlab.storage import Store
from vozlab.ui import ImportDialog, MainWindow, PackBrowserDialog
from vozlab.packs import PackEntry, VoicePack, write_pack
from vozlab.models import Candidate, Sound
from PySide6.QtCore import Qt


@pytest.fixture(scope="session")
def app():
    application = QApplication.instance() or QApplication([])
    application.setStyle("Fusion")
    # The Windows offscreen plugin does not enumerate system fonts itself.
    for font in ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/msyh.ttc"):
        if Path(font).exists():
            QFontDatabase.addApplicationFont(font)
    application.setFont(QFont("Segoe UI", 10))
    return application


def wait(window, app):
    until = time.monotonic() + 25
    while window.busy or any(j.isRunning() for j in window.jobs):
        assert time.monotonic() < until, "GUI job did not complete"
        app.processEvents(); time.sleep(.01)  # release the GIL for Python SSH/file workers
    app.processEvents()


def test_demo_backup_replace_restore_and_search(app, tmp_path, monkeypatch):
    window = MainWindow(Store(tmp_path / "state"), demo=True)
    errors = []
    window.show_error = errors.append
    window.show(); app.processEvents()
    assert window.sounds.rowCount() == 84
    assert "Demostración" in window.connection_badge.text()
    assert not window.robot_play_button.isEnabled()
    source = tmp_path / "new.wav"; source.write_bytes(tone(99))
    name = window.selected_name
    before = window.library.snapshot.sounds[name].data
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(source), ""))
    window.choose_button.click(); wait(window, app)
    assert not errors, errors
    assert window.replace_button.isEnabled()

    def approve_backup():
        for widget in app.topLevelWidgets():
            if isinstance(widget, QMessageBox):
                for b in widget.buttons():
                    if b.text() == "Crear backup y continuar":
                        b.click(); return
        raise AssertionError("Backup prompt was not shown")

    QTimer.singleShot(100, approve_backup)
    window.replace_button.click(); wait(window, app)
    assert not errors, errors
    assert window.store.has_original(window.library.snapshot)
    assert not window.backup_button.isEnabled()
    assert not window.backup_shortcut.isEnabled()
    assert window.backup_shortcut.text() == "Backup guardado"
    assert window.store.modified(window.library.snapshot, name)
    assert window.restore_button.isEnabled()
    window.restore_button.click(); wait(window, app)
    assert window.library.snapshot.sounds[name].data == before
    assert not window.restore_button.isEnabled()
    assert not window.backup_button.isEnabled()
    window.search.setText("Cargando batería"); app.processEvents()
    assert sum(not window.sounds.isRowHidden(i) for i in range(84)) == 1
    window.close(); app.processEvents()


def test_pack_mapping_rejects_two_sources_for_one_target(app, tmp_path):
    window = MainWindow(Store(tmp_path), demo=True)
    names = list(window.library.snapshot.sounds)[:2]
    pack = VoicePack("Two", [PackEntry(names[0], tone(2)), PackEntry(names[1], tone(3))], ["gadnic-ac701"])
    dialog = ImportDialog(pack, window.library.snapshot)
    assert dialog.apply_button.isEnabled()
    dialog.targets[1].setCurrentIndex(dialog.targets[1].findData(names[0]))
    assert not dialog.apply_button.isEnabled()
    dialog.close(); window.close(); app.processEvents()


def test_library_and_pack_browser_share_frequent_sound_order(app, tmp_path):
    from test_sound_order import FIRST
    from test_z1300_catalogue import ac701_pack, z1300_library
    from vozlab.sound_order import ordered_pack
    folder = tmp_path / "voicepacks"; folder.mkdir()
    pack = ac701_pack()
    write_pack(folder / "test.zip", "All voices", [Sound(e.target, e.data) for e in pack.entries], {}, "gadnic-ac701")
    window = MainWindow(Store(tmp_path / "state"), demo=True, pack_directory=folder)
    assert [window.sounds.item(i, 1).text() for i in range(9)] == FIRST
    assert window.selected_name == FIRST[0]
    dialog = PackBrowserDialog(window)
    dialog.show(); wait(dialog, app)
    assert [dialog.audios.item(i, 1).text() for i in range(9)] == FIRST
    assert dialog.selected_entry().target == FIRST[0]
    assert dialog.gain.currentData() == 12
    dialog.close(); app.processEvents()
    window.load_library(z1300_library(tmp_path / "z-state"))
    assert window.sounds.item(0, 1).text() == "auto_clean.wav"
    assert window.sounds.item(1, 1).text() == "recharge.wav"
    review = ImportDialog(pack, window.library.snapshot)
    assert review.selected()[0][1] == "auto_clean.wav"
    review.close(); window.close(); app.processEvents()


def test_adjacent_packs_can_be_listened_offline_and_loaded_when_connected(app, tmp_path, monkeypatch):
    folder = tmp_path / "voicepacks"
    folder.mkdir()
    sound = Sound("充电中.wav", tone(12))
    write_pack(folder / "test.vozlab.zip", "Test voice", [sound], {sound.name: "Charging"}, "gadnic-ac701")
    window = MainWindow(Store(tmp_path / "state"), pack_directory=folder)
    dialog = PackBrowserDialog(window)
    dialog.show(); wait(dialog, app)
    assert dialog.pack.name == "Test voice"
    assert dialog.listen_button.isEnabled()
    assert not dialog.load_button.isEnabled()
    assert not dialog.robot_button.isEnabled()
    heard = []
    monkeypatch.setattr(window, "play_bytes", heard.append)
    dialog.listen_button.click()
    wait(dialog, app)
    from vozlab.audio import boost_audio
    assert dialog.gain.currentData() == 12
    assert heard == [boost_audio(sound.data, 12)]
    dialog.gain.setCurrentIndex(dialog.gain.findData(0))
    dialog.listen_button.click(); wait(dialog, app)
    assert heard[-1] == sound.data
    dialog.close(); app.processEvents()
    window.demo()
    dialog = PackBrowserDialog(window)
    dialog.show(); wait(dialog, app)
    assert dialog.load_button.isEnabled()
    assert not dialog.robot_button.isEnabled()
    dialog.load_button.click()
    assert dialog.result() == QDialog.DialogCode.Accepted
    window.close(); app.processEvents()


def test_pack_robot_preview_is_temporary_and_adapts_format(app, tmp_path):
    folder = tmp_path / "voicepacks"; folder.mkdir()
    from vozlab.audio import convert_audio
    from vozlab.models import AudioFormat
    source = tmp_path / "source.wav"; source.write_bytes(tone(42))
    different = convert_audio(source, AudioFormat(24000, 1, 2))
    write_pack(folder / "test.zip", "Preview", [Sound("充电中.wav", different)], {}, "gadnic-ac701")
    window = MainWindow(Store(tmp_path / "state"), demo=True, pack_directory=folder)
    from dataclasses import replace
    snapshot = window.library.snapshot
    window.library.snapshot = replace(snapshot, device=replace(snapshot.device, demo=False))
    calls = []
    window.library.remote.play_audio = lambda name, data: calls.append((name, data))
    before = {n: s.hash for n, s in snapshot.sounds.items()}
    dialog = PackBrowserDialog(window)
    dialog.show(); wait(dialog, app)
    assert dialog.robot_button.isEnabled()
    dialog.robot_button.click(); wait(window, app)
    from vozlab.models import inspect_wav
    assert len(calls) == 1
    assert inspect_wav(calls[0][1]).format == snapshot.sounds[calls[0][0]].info.format
    assert before == {n: s.hash for n, s in window.library.snapshot.sounds.items()}
    assert not window.store.has_original(window.library.snapshot)
    assert "no se instaló" in dialog.message.text()
    dialog.close(); window.close(); app.processEvents()


def test_import_zip_review_backup_and_apply_from_ui(app, tmp_path, monkeypatch):
    window = MainWindow(Store(tmp_path / "state"), demo=True)
    window.show(); app.processEvents()
    names = list(window.library.snapshot.sounds)[:2]
    before = {n: window.library.snapshot.sounds[n].data for n in names}
    sounds = [Sound(n, tone(80 + i)) for i, n in enumerate(names)]
    path = tmp_path / "test.vozlab.zip"
    write_pack(path, "Test import", sounds, {n: "Referencia de prueba" for n in names}, "gadnic-ac701")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(path), ""))
    errors, steps = [], []
    window.show_error = errors.append

    def dialogs():
        modal = app.activeModalWidget()
        if isinstance(modal, ImportDialog):
            assert len(modal.selected()) == 2
            steps.append("review")
            modal.apply_button.click()
        elif isinstance(modal, QMessageBox):
            for b in modal.buttons():
                if b.text() == "Crear backup y continuar":
                    steps.append("backup")
                    b.click()

    timer = QTimer(); timer.timeout.connect(dialogs); timer.start(20)
    window.import_button.click(); wait(window, app)
    timer.stop()
    assert not errors, errors
    assert steps == ["review", "backup"]
    for sound in sounds:
        from vozlab.audio import boost_audio
        assert window.library.snapshot.sounds[sound.name].data == boost_audio(sound.data, 12)
        assert window.store.original(window.library.snapshot.device, sound.name).data == before[sound.name]
        assert window.reference(sound.name) == "Referencia de prueba"
    assert "2 sonido(s) reemplazado(s) y verificado(s)" in window.status.text()
    window.close(); app.processEvents()


def test_black_default_theme_persists_choice_and_keeps_pending_audio(app, tmp_path):
    store = Store(tmp_path)
    window = MainWindow(store, demo=True)
    assert window.theme == "dark"
    pending = tone(50)
    window.pending = pending
    window.pending_name = window.selected_name
    window.theme_button.click()
    assert window.theme == "light"
    assert store.preference("theme") == "light"
    assert window.pending == pending
    window.close(); app.processEvents()
    reopened = MainWindow(store, demo=True)
    assert reopened.theme == "light"
    reopened.theme_button.click()
    assert reopened.theme == "dark"
    reopened.close(); app.processEvents()


def test_model_popup_keyboard_and_profile_fields(app, tmp_path):
    window = MainWindow(Store(tmp_path))
    window.show(); app.processEvents()
    window.profile.showPopup(); app.processEvents()
    assert window.profile.view().isVisible()
    QTest.keyClick(window.profile.view(), Qt.Key.Key_End)
    QTest.keyClick(window.profile.view(), Qt.Key.Key_Return)
    app.processEvents()
    assert window.profile.currentData() == "experimental"
    assert window.path_fields.isVisible()
    assert window.credentials.isVisible()
    window.profile.setCurrentIndex(0)
    assert not window.path_fields.isVisible()
    assert window.factory.isChecked()
    window.close(); app.processEvents()


def test_z1300_profile_sets_directory_factory_access_and_scoped_ssh(app, tmp_path, monkeypatch):
    window = MainWindow(Store(tmp_path))
    window.show(); app.processEvents()
    window.profile.setCurrentIndex(window.profile.findData("gadnic-z1300"))
    assert window.directory.text() == "/usr/default"
    assert window.legacy_ssh.isChecked()
    assert window.path_fields.isVisible()
    monkeypatch.setattr(window, "perform_connection", lambda: None)
    window.ip.setText("192.168.1.50")
    window.connect_button.click()
    assert window.options.username == "root"
    assert window.options.password == "Bv2018"
    assert window.options.directory == "/usr/default"
    assert window.options.legacy_ssh
    window.profile.setCurrentIndex(0)
    assert window.directory.text() == "/usr/local/voice"
    assert not window.legacy_ssh.isChecked()
    window.connect_button.click()
    assert window.options.password == "123"
    assert not window.options.legacy_ssh
    window.close(); app.processEvents()


def test_z1300_pack_review_converts_stereo_and_leaves_unmapped_originals(app, tmp_path):
    from test_z1300_catalogue import z1300_library, ac701_pack
    window = MainWindow(Store(tmp_path))
    library = z1300_library(tmp_path)
    window.load_library(library)
    before = {n: s.hash for n, s in library.snapshot.sounds.items()}
    library.backup()
    def apply_review():
        modal = app.activeModalWidget()
        assert isinstance(modal, ImportDialog)
        assert len(modal.selected()) == 32
        assert "charging.wav" in [target for _, target in modal.selected()]
        modal.apply_button.click()
    QTimer.singleShot(50, apply_review)
    window.review_pack(ac701_pack()); wait(window, app)
    from vozlab.catalogues import adapt_voicepack
    adapted = adapt_voicepack(ac701_pack(), library.snapshot)
    changed = {entry.target for entry in adapted.pack.entries}
    assert len(changed) == 32
    for name, sound in library.snapshot.sounds.items():
        if name in changed:
            assert sound.info.format.channels == 2
            assert sound.info.format.rate == 11025
            assert sound.hash != before[name]
        else:
            assert sound.hash == before[name]
    window.close(); app.processEvents()


def test_remembered_connection_reconnects_and_manual_disconnect_stops_retry(app, tmp_path, monkeypatch):
    from dataclasses import replace
    from vozlab import ui
    from vozlab.demo import DemoRemote
    from vozlab.session import save_connection
    from vozlab.remote import ConnectionOptions
    from vozlab import device_state
    def no_network(*args, **kwargs): raise ValueError("test telemetry offline")
    monkeypatch.setattr(device_state, "read_display", no_network)
    store = Store(tmp_path)
    save_connection(store, ConnectionOptions("192.168.1.50"), factory=True, automatic=True)
    calls = []
    broken = [False]
    def connect(options, hosts):
        from test_connection_state import MIXER
        calls.append(options)
        remote = DemoRemote()
        remote.device = replace(remote.device, demo=False, host=options.host)
        def run(*args, **kwargs):
            if broken[0]: raise OSError("test connection lost")
            return MIXER.encode()
        remote.run = run
        return remote
    monkeypatch.setattr(ui.SSHRemote, "connect", connect)
    window = MainWindow(store)
    QTest.qWait(300); wait(window, app)
    assert len(calls) == 1 and calls[0].password == "123"
    assert window.library and window.ip.text() == "192.168.1.50"
    broken[0] = True
    window.poll_state(); wait(window, app)
    assert window.library is None and window.auto_retry
    broken[0] = False
    window.poll_state(); wait(window, app)
    assert len(calls) == 2
    window.disconnect_button.click()
    window.poll_state(); wait(window, app)
    assert len(calls) == 2 and window.library is None
    window.factory.setChecked(False)
    window.password.setText("custom-test-password")
    window.connect_device(); wait(window, app)
    assert calls[-1].password == "custom-test-password"
    window.disconnect()
    assert not window.password.text()
    window.connect_device(); wait(window, app)
    assert calls[-1].password == "custom-test-password"
    window.close(); app.processEvents()


def test_pack_gain_is_applied_and_original_backup_stays_unchanged(app, tmp_path):
    from vozlab.audio import boost_audio
    window = MainWindow(Store(tmp_path), demo=True)
    name = window.selected_name
    original = window.library.snapshot.sounds[name].data
    window.library.backup()
    pack = VoicePack("Louder", [PackEntry(name, tone(50))], ["gadnic-ac701"])
    def approve():
        modal = app.activeModalWidget()
        assert isinstance(modal, ImportDialog)
        modal.gain.setCurrentIndex(modal.gain.findData(6))
        modal.apply_button.click()
    QTimer.singleShot(50, approve)
    window.review_pack(pack); wait(window, app)
    assert window.library.snapshot.sounds[name].data == boost_audio(pack.entries[0].data, 6)
    assert window.store.original(window.library.snapshot.device, name).data == original
    window.close(); app.processEvents()


def test_automatic_unknown_host_stops_without_trust_dialog(app, tmp_path, monkeypatch):
    from vozlab import ui
    from vozlab.remote import ConnectionOptions, TrustRequired
    from vozlab.session import save_connection
    import paramiko
    save_connection(Store(tmp_path), ConnectionOptions("192.168.1.50"), factory=True, automatic=True)
    key = paramiko.RSAKey.generate(1024)
    def connect(*args): raise TrustRequired("192.168.1.50", key)
    monkeypatch.setattr(ui.SSHRemote, "connect", connect)
    def forbidden(*args): raise AssertionError("Automatic reconnect must not accept an unknown host")
    monkeypatch.setattr(QMessageBox, "question", forbidden)
    window = MainWindow(Store(tmp_path))
    QTest.qWait(300); wait(window, app)
    assert not window.auto_retry and window.library is None
    window.close(); app.processEvents()


def test_gain_is_previewed_before_selected_sound_is_replaced(app, tmp_path):
    from vozlab.audio import boost_audio
    window = MainWindow(Store(tmp_path), demo=True)
    name = window.selected_name
    original = window.library.snapshot.sounds[name].data
    def approve():
        modal = app.activeModalWidget()
        assert isinstance(modal, QDialog)
        modal.accept()
    QTimer.singleShot(50, approve)
    window.increase_voice_level(); wait(window, app)
    assert window.pending_name == name and window.pending == boost_audio(original, 12)
    assert window.library.snapshot.sounds[name].data == original
    assert not window.store.has_original(window.library.snapshot)
    window.close(); app.processEvents()


def test_sound_list_scrolls_with_fixed_actions_at_minimum_window_size(app, tmp_path):
    window = MainWindow(Store(tmp_path), demo=True)
    window.show_page(0)
    window.resize(1060, 750)
    window.show(); app.processEvents()
    assert window.size().width() == 1060
    assert window.size().height() == 750
    assert not window.detail.findChildren(QScrollArea)
    assert window.sounds.rowHeight(0) == 38
    QTest.qWait(30); app.processEvents()  # finish deferred native layout before measuring
    positions = [b.mapTo(window, b.rect().topLeft()) for b in
                 (window.play_button, window.replace_button, window.restore_button)]
    scroll = window.sounds.verticalScrollBar()
    assert scroll.maximum() > 0
    scroll.setValue(scroll.maximum()); app.processEvents()
    assert positions == [b.mapTo(window, b.rect().topLeft()) for b in
                         (window.play_button, window.replace_button, window.restore_button)]
    for b in (window.play_button, window.robot_play_button, window.choose_button,
              window.preview_pending, window.robot_pending_button,
              window.replace_button, window.restore_button):
        assert b.isVisible()
        assert window.rect().contains(b.mapTo(window, b.rect().bottomRight()))
        assert window.detail.rect().contains(b.mapTo(window.detail, b.rect().bottomRight()))
    window.close(); app.processEvents()


def test_scan_is_automatic_and_keeps_manual_candidate_list(app, tmp_path, monkeypatch):
    from vozlab import ui
    window = MainWindow(Store(tmp_path))
    window.show(); app.processEvents()
    candidates = [Candidate("192.168.1.50", "Posible AC701", mac="AA:BB:CC:DD:EE:FF",
                            confidence=2, profile="gadnic-ac701")]
    monkeypatch.setattr(ui, "local_networks", lambda: [("Wi-Fi", "192.168.1.0/24")])
    networks_seen = []
    def scan(networks, progress):
        networks_seen.extend(networks)
        return candidates
    monkeypatch.setattr(ui, "scan_networks", scan)
    connections = []
    monkeypatch.setattr(window, "connect_device", lambda: connections.append(window.ip.text()))
    window.scan_button.click(); wait(window, app)
    assert networks_seen == ["192.168.1.0/24"]
    assert window.ip.text() == "192.168.1.50"
    assert "AA:BB:CC:DD:EE:FF" in window.status.text()
    assert window.results_button.isVisible()
    assert connections == ["192.168.1.50"]
    window.candidates.append(Candidate("192.168.1.60", "Otro equipo", mac="11:22:33:44:55:66"))
    def choose_other():
        dialog = app.activeModalWidget()
        assert isinstance(dialog, QDialog)
        listing = dialog.findChild(QListWidget)
        assert "11:22:33:44:55:66" in listing.item(1).text()
        listing.setCurrentRow(1)
        dialog.accept()
    QTimer.singleShot(50, choose_other)
    window.results_button.click()
    assert window.ip.text() == "192.168.1.60"
    assert connections == ["192.168.1.50"]  # picking from the list remains manual
    picked = []
    monkeypatch.setattr(window, "show_candidates", lambda: picked.append(True))
    window.discovery_finished([Candidate("192.168.1.2", "Unknown SSH")])
    assert picked == [True]
    assert connections == ["192.168.1.50"]
    window.close(); app.processEvents()


def test_discovery_auto_connect_reads_library_with_selected_credentials(app, tmp_path, monkeypatch):
    from vozlab import ui
    from vozlab.demo import DemoRemote
    window = MainWindow(Store(tmp_path))
    calls = []
    def connect(options, known_hosts):
        calls.append(options)
        return DemoRemote()
    monkeypatch.setattr(ui.SSHRemote, "connect", connect)
    monkeypatch.setattr(ui, "local_networks", lambda: [("Wi-Fi", "192.168.1.0/24")])
    monkeypatch.setattr(ui, "scan_networks", lambda *a: [
        Candidate("192.168.1.50", "AC701 probable", confidence=2, profile="gadnic-ac701"),
        Candidate("192.168.1.60", "Otro SSH")])
    window.factory.setChecked(False)
    window.user.setText("owner")
    window.password.setText("custom-password")
    errors = []
    window.show_error = errors.append
    window.scan_button.click(); wait(window, app)
    assert not errors
    assert len(calls) == 1
    assert calls[0].host == "192.168.1.50"
    assert calls[0].username == "owner"
    assert calls[0].password == "custom-password"
    assert window.library is not None
    assert window.sounds.rowCount() == 84
    window.close(); app.processEvents()



def test_category_filter_chips_and_waveform_preview(app, tmp_path):
    window = MainWindow(Store(tmp_path), demo=True)
    window.show(); app.processEvents()
    assert window.active_category == "all"
    assert sum(not window.sounds.isRowHidden(i) for i in range(84)) == 84
    window.category_buttons["frequent"].click(); app.processEvents()
    assert window.active_category == "frequent"
    frequent_visible = sum(not window.sounds.isRowHidden(i) for i in range(84))
    assert 10 <= frequent_visible < 84
    window.category_buttons["all"].click(); app.processEvents()
    assert sum(not window.sounds.isRowHidden(i) for i in range(84)) == 84
    assert not window.waveform.is_pending
    assert "ACTUAL" in window.waveform.mode_label
    window.close(); app.processEvents()


def test_lidar_map_control_and_maintenance_modules_in_demo(app, tmp_path):
    window = MainWindow(Store(tmp_path), demo=True)
    window.show(); app.processEvents()
    # Switch to Mapa y Control (page 3)
    window.nav[3].click(); app.processEvents()
    assert window.pages.currentIndex() == 3
    assert window.lidar_map.frame is not None
    assert window.lidar_map.frame.width == 116
    assert "2,489 m²" in window.kpi_area_val.text()

    # Trigger suction Turbo (level 3)
    window.suction_buttons[3].click(); wait(window, app)
    assert window.suction_buttons[3].isChecked()
    assert "Turbo" in window.status.text()

    # Trigger click-to-go target selection and execution
    window.lidar_map._on_map_target_selected(45, 60, 658, 508) if hasattr(window.lidar_map, "_on_map_target_selected") else window._on_map_target_selected(45, 60, 658, 508)
    assert window.goto_button.isEnabled()
    window.goto_button.click(); wait(window, app)
    assert window.lidar_map.frame.robot_x == 45 and window.lidar_map.frame.robot_y == 60

    # Trigger manual D-Pad forward (dir_code = 3)
    window.dpad_fwd.click(); wait(window, app)
    assert window.lidar_map.frame.robot_y == 58

    # Switch to Mantenimiento (page 4) and reset a consumable
    window.nav[4].click(); app.processEvents()
    assert window.pages.currentIndex() == 4
    pct_lbl, gauge = window.consumable_widgets["filter"]
    assert pct_lbl.text() == "84%"
    window.run_robot_cmd("reset_consumable", key="filter"); wait(window, app)
    assert pct_lbl.text() == "100%" and gauge.pct == 100.0
    window.close(); app.processEvents()


def test_real_control_capabilities_and_stop_during_busy_operation(app, tmp_path):
    """Use a demo library as inert data: never connect or execute a real command."""
    from dataclasses import replace
    import threading
    window = MainWindow(Store(tmp_path), demo=True)
    window.state_timer.stop()
    library = window.library
    device = replace(library.snapshot.device, demo=False, profile="gadnic-ac701")
    library.snapshot = replace(library.snapshot, device=device)
    library.remote.device = device
    window.set_connected(True)
    assert window.dpad_fwd.isEnabled() and window.btn_stop_mode.isEnabled()
    assert all(not b.isEnabled() for b in window.water_buttons.values())
    assert all(not b.isEnabled() for b in window.consumable_reset_buttons.values())
    assert not window.btn_collect_dust.isEnabled()
    window._on_map_target_selected(40, 50, 600, 700)
    assert window.goto_button.isEnabled()
    window.busy = True
    window.set_connected(True)
    assert not window.dpad_fwd.isEnabled() and not window.goto_button.isEnabled()
    assert window.dpad_stop.isEnabled() and window.btn_stop_mode.isEnabled()
    cancel = threading.Event()
    library.remote._manual_cancel = cancel
    window.run_robot_cmd("manual", dir_code=4)
    assert cancel.is_set() and not window.jobs
    window.run_robot_cmd("mode", mode=16)
    assert window._pending_robot_stop and not window.jobs
    window._pending_robot_stop = False
    window.busy = False
    other = replace(device, profile="gadnic-z1300")
    library.snapshot = replace(library.snapshot, device=other)
    library.remote.device = other
    window.set_connected(True)
    window._on_map_target_selected(40, 50, 600, 700)
    assert not window.goto_button.isEnabled() and not window.dpad_fwd.isEnabled()
    window.close(); app.processEvents()


def test_wasd_only_controls_map_and_never_while_typing(app, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QLineEdit
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import QEvent
    window = MainWindow(Store(tmp_path), demo=True)
    window.show(); window.activateWindow(); app.processEvents()
    window.show_page(3)
    window.dpad_fwd.setFocus(); app.processEvents()
    calls = []
    monkeypatch.setattr(window, "run_robot_cmd", lambda action, **kw: calls.append((action, kw)))
    for key, direction in ((Qt.Key.Key_W, 3), (Qt.Key.Key_A, 0), (Qt.Key.Key_S, 2), (Qt.Key.Key_D, 1)):
        QTest.keyPress(window.dpad_fwd, key)
        assert "Presionando" in window.manual_key_status.text()
        assert sum(bool(b.property("keyHeld")) for b in (window.dpad_fwd, window.dpad_left, window.dpad_back, window.dpad_right)) == 1
        repeated = QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, '', True)
        QApplication.sendEvent(window.dpad_fwd, repeated)
        QTest.keyRelease(window.dpad_fwd, key)
        assert not any(b.property("keyHeld") for b in (window.dpad_fwd, window.dpad_left, window.dpad_back, window.dpad_right))
        assert calls[-2:] == [("manual", {"dir_code": direction}), ("manual", {"dir_code": 4})]
    assert len(calls) == 8
    QTest.keyPress(window.dpad_fwd, Qt.Key.Key_Space)
    assert window.dpad_stop.property("keyHeld")
    QTest.keyRelease(window.dpad_fwd, Qt.Key.Key_Space)
    assert not window.dpad_stop.property("keyHeld")
    calls.clear()
    edit = QLineEdit(window); edit.show(); edit.setFocus(); app.processEvents()
    QTest.keyClicks(edit, "wasd")
    assert edit.text() == "wasd" and not calls
    edit.hide(); window.show_page(0); window.sounds.setFocus(); app.processEvents()
    QTest.keyClick(window.sounds, Qt.Key.Key_W)
    assert not calls
    window.show_page(3); window.dpad_fwd.setFocus(); app.processEvents()
    QTest.keyPress(window.dpad_fwd, Qt.Key.Key_W)
    QApplication.sendEvent(window, QEvent(QEvent.Type.WindowDeactivate))
    assert calls[-1] == ("manual", {"dir_code": 4})
    window.close(); app.processEvents()
