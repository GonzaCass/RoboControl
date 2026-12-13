"""Control regression tests: no robot connections, motors or speakers."""
import struct

import pytest

from vozlab import device_state
from vozlab.device_state import execute_robot_command, _send_uds_commands
from vozlab.display_protocol import arm32_uds_sender_elf
from vozlab.models import Device, VozLabError


class Remote:
    device = Device("192.168.1.50", "test", "/usr/local/voice")

    def __init__(self):
        self.files = {}
        self.scripts = []
        self.deliveries = []
        self.fail_message = None
        self.cancel_on_move = False
        self.corrupt = False
        self.audio = []

    def upload_bytes(self, command, data, timeout):
        self.scripts.append(command)
        if command.startswith("cat > "):
            self.files[command[6:]] = data
            return
        assert self.files[command] in (arm32_uds_sender_elf(), arm32_uds_sender_elf(500))
        path = data[2:110].split(b"\0", 1)[0].decode()
        port = int(path.removeprefix("/tmp/uds"))
        payload = data[112:]
        message = struct.unpack_from("<I", payload)[0]
        self.deliveries.append((port, message, payload))
        if message == self.fail_message:
            raise VozLabError("kernel sendto rejected packet")
        if self.cancel_on_move and message == 14004:
            self._manual_cancel.set()

    def run(self, command, **kwargs):
        self.scripts.append(command)
        if command.startswith("cat "):
            return b"" if self.corrupt else self.files[command[4:]]
        if command.startswith("rm -f "):
            self.files.pop(command[6:], None)
        return b""

    def play_audio(self, name): self.audio.append(name)


def test_manual_jog_coordinates_owners_and_always_ends_in_native_stop():
    remote = Remote()
    remote.cancel_on_move = True
    message = execute_robot_command(remote, "manual", dir_code=3)
    assert "enviada" in message and "ejecutado" not in message
    assert [d[:2] for d in remote.deliveries] == [(40602, 15002), (40702, 16007), (40707, 16007), (40601, 14004),
                                                (40601, 14001), (40702, 16007), (40707, 16007)]
    assert remote.deliveries[3][2] == struct.pack("<IIiiii",14004,3,0,230,230,0)
    assert remote.deliveries[-3][2] == struct.pack("<IIiiii", 14001, 3, 0, 0, 0, 0)
    assert remote.deliveries[-1][2] == struct.pack("<IIii", 16007, 1, -1, 0)
    assert not remote.files and not hasattr(remote, "_manual_cancel")
    assert not any("base64" in command or "sed " in command for command in remote.scripts)


def test_failed_motion_surfaces_error_but_still_delivers_wheel_stop(monkeypatch):
    remote = Remote(); remote.fail_message = 14004
    def forbidden(*args, **kwargs): raise AssertionError("No TCP fallback or duplicate command")
    monkeypatch.setattr(device_state, "send_display_command", forbidden)
    with pytest.raises(VozLabError, match="sendto rejected"):
        execute_robot_command(remote, "manual", dir_code=3)
    assert remote.deliveries[-3][:2] == (40601, 14001)
    assert not remote.files


def test_corrupt_or_zero_byte_helper_never_executes():
    remote = Remote(); remote.corrupt = True
    with pytest.raises(VozLabError, match="verificación"):
        _send_uds_commands(remote, [(40601, 14001, [1, 0, 0])])
    assert remote.deliveries == [] and not remote.files


def test_autonomous_stop_helper_is_restricted_to_wheel_jobs():
    remote = Remote()
    with pytest.raises(VozLabError, match="ruedas"):
        _send_uds_commands(remote, [(40602, 15002, [1])], auto_stop_ms=500)
    assert not remote.scripts
    for invalid_duration in (-1, 1, 1001):
        with pytest.raises(ValueError): arm32_uds_sender_elf(invalid_duration)


@pytest.mark.parametrize("request_mode, native", [(1, 1), (2, 2), (9, 7), (10, 6), (15, 23), (16, 24), (17, 25)])
def test_missions_use_master_service_not_navigation_or_charger(request_mode, native):
    remote = Remote()
    execute_robot_command(remote, "mode", mode=request_mode)
    assert remote.deliveries[-1] == (40602, 15002, struct.pack("<IIiiii", 15002, 1, native, 0, 0, 0))
    assert [d[:2] for d in remote.deliveries[:2]] == [(40702, 16007), (40707, 16007)]


def test_go_to_and_suction_match_firmware_receivers():
    remote = Remote()
    execute_robot_command(remote, "mode", mode=13, x_abs=650, y_abs=510)
    assert remote.deliveries[-1] == (40602, 15002, struct.pack("<IIiiii", 15002, 3, 5, 650, 510, 0))
    execute_robot_command(remote, "suction", level=3)
    assert remote.deliveries[-1] == (40605, 15004, struct.pack("<IIi", 15004, 1, 3) + bytes(9))
    assert not any("config_info.log" in command for command in remote.scripts)


@pytest.mark.parametrize("action,kwargs", [("setting", {"key": "hot_water_switch", "value": 1}),
                                          ("station", {"op": "wash"}), ("cistern", {"level": 2}),
                                          ("work_mode", {"mode": 1}), ("reset_consumable", {"key": "filter"}),
                                          ("save_map", {})])
def test_unvalidated_features_never_write_or_claim_success(action, kwargs):
    remote = Remote()
    with pytest.raises(VozLabError, match="validada"):
        execute_robot_command(remote, action, **kwargs)
    assert not remote.deliveries and not remote.scripts


def test_unknown_modes_and_other_models_never_default_to_starting_cleaning():
    from dataclasses import replace
    remote = Remote()
    with pytest.raises(VozLabError): execute_robot_command(remote, "mode", mode=999)
    remote.device = replace(remote.device, profile="gadnic-z1300")
    with pytest.raises(VozLabError, match="modelo"):
        execute_robot_command(remote, "manual", dir_code=3)
    assert not remote.deliveries


def test_locate_uses_correct_voice_and_does_not_choose_a_random_file():
    remote = Remote()
    execute_robot_command(remote, "locate")
    assert remote.audio == ["我在这里.wav"] and not remote.scripts
