import io
import json
import os
import wave
from array import array
from dataclasses import replace

import pytest

from vozlab.audio import boost_audio
from vozlab.demo import tone
from vozlab.device_state import parse_state, read_state, set_volume
from vozlab.models import Device, VozLabError, inspect_wav
from vozlab.remote import ConnectionOptions
from vozlab.session import save_connection, last_connection, forget_connection, protect
from vozlab.storage import Store

MIXER = """VOZLAB_STATE_V1
Simple mixer control 'ADC gain volume',0
  Capabilities: volume volume-joined
  Playback channels: Mono
  Limits: 0 - 7
  Mono: 7 [100%]
Simple mixer control 'LINEOUT volume',0
  Capabilities: volume volume-joined
  Playback channels: Mono
  Limits: 0 - 31
  Mono: 30 [97%]
APP_VOLUME=100
"""


def test_health_does_not_guess_activity_or_battery_and_ignores_microphone_gain():
    state = parse_state(MIXER, "gadnic-ac701")
    assert state.battery is None and state.activity is None
    assert state.volume == 97 and state.app_volume == 100
    assert state.volume_control == "LINEOUT volume"
    assert not parse_state(MIXER, "gadnic-z1300").volume_control
    kernel = parse_state("VOZLAB_STATE_V1\nBATTERY=56\nPOWER=Charging\n", "experimental")
    assert kernel.battery == 56 and kernel.activity == "Cargando"
    assert parse_state("VOZLAB_STATE_V1\nBATTERY=255\nPOWER=Discharging", "experimental").battery is None
    with pytest.raises(VozLabError): parse_state("bad response", "gadnic-ac701")


def test_volume_changes_only_recognized_output_and_checks_readback():
    class Remote:
        device = Device("test", "key", "/usr/local/voice")
        changed = False
        calls = []
        def run(self, command, **kwargs):
            self.calls.append(command)
            if command.startswith("amixer -c 0 sset"):
                assert command == "amixer -c 0 sset 'LINEOUT volume' 100%"
                self.changed = True
                return b""
            return (MIXER.replace("30 [97%]", "31 [100%]") if self.changed else MIXER).encode()
    remote = Remote()
    assert set_volume(remote, 100).volume == 100
    assert len(remote.calls) == 3
    assert not any("sset" in c and "ADC" in c for c in remote.calls)
    with pytest.raises(VozLabError): set_volume(remote, "100; reboot")
    remote.device = replace(remote.device, profile="gadnic-z1300")
    with pytest.raises(VozLabError, match="compatible"): set_volume(remote, 90)


@pytest.mark.skipif(os.name != "nt", reason="Windows user-bound DPAPI")
def test_last_connection_encrypts_password_and_forgets_secret(tmp_path):
    store = Store(tmp_path)
    secret = "test-SSH-password-not-a-real-key"
    options = ConnectionOptions("192.168.1.22", password=secret)
    save_connection(store, options, factory=False, automatic=True)
    assert secret not in (tmp_path / "preferences.json").read_text()
    assert secret.encode() not in (tmp_path / "connection.secret").read_bytes()
    record, restored = last_connection(store)
    assert record["automatic"] and restored.password == secret
    assert protect(protect(b"hello"), decrypt=True) == b"hello"
    forget_connection(store)
    assert last_connection(store) == (None, None)
    assert not (tmp_path / "connection.secret").exists()


def test_factory_connection_restores_correct_model_without_saving_password(tmp_path):
    store = Store(tmp_path)
    options = ConnectionOptions("192.168.1.22", directory="/usr/default", profile="gadnic-z1300", legacy_ssh=True)
    save_connection(store, options, factory=True, automatic=True)
    record, restored = last_connection(store)
    assert restored.password == "Bv2018" and restored.legacy_ssh
    assert "Bv2018" not in (tmp_path / "preferences.json").read_text()


def samples(data):
    with wave.open(io.BytesIO(data), "rb") as audio:
        return array("h", audio.readframes(audio.getnframes()))


def test_voice_gain_increases_level_without_clipping_or_changing_format():
    original = tone(1)
    raised = boost_audio(original, 6)
    assert inspect_wav(original).format == inspect_wav(raised).format
    assert max(abs(n) for n in samples(raised)) > 1.8 * max(abs(n) for n in samples(original))
    assert max(abs(n) for n in samples(boost_audio(original, 12))) < 32767
    with pytest.raises(VozLabError): boost_audio(original, 100)
