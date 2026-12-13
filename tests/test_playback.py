import pytest

from vozlab.demo import tone
from vozlab.models import Device, VozLabError
from vozlab.remote import SSHRemote


def remote():
    result = SSHRemote(None, Device("test", "key", "/usr/local/voice"))
    result.read_sound = lambda name: tone(1)
    return result


def test_playback_uses_only_existing_sound_and_no_device_control():
    r = remote()
    commands = []
    r.run = lambda command, **kwargs: commands.append(command) or b""
    r.play_audio("充电中.wav")
    assert len(commands) == 1
    script = commands[0]
    assert "aplay -q '/usr/local/voice/充电中.wav'" in script
    assert "VOZLAB_AUDIO_BUSY" in script and "trap 'rmdir" in script
    for forbidden in ("kill", "amixer", "node_voice", "reboot", "chmod", "mv "):
        assert forbidden not in script


@pytest.mark.parametrize("error,message", [("VOZLAB_AUDIO_BUSY", "ocupada"), ("VOZLAB_NO_APLAY", "no tiene aplay"), ("VOZLAB_LOCKED", "en curso")])
def test_player_errors_do_not_stop_services(error, message):
    r = remote()
    def fail(command, **kwargs):
        raise VozLabError(error)
    r.run = fail
    with pytest.raises(VozLabError, match=message):
        r.play_audio("test.wav")


def test_preview_uses_verified_tmp_file_and_cleans_it():
    r = remote()
    data = tone(10)
    commands = []
    class Channel:
        def sendall(self, value):
            assert value == data
        def shutdown_write(self):
            pass
        def close(self):
            pass
    r._channel = lambda command: commands.append(command) or Channel()
    r._collect = lambda channel, **kwargs: b""
    def run(command, **kwargs):
        commands.append(command)
        return data if command.startswith("cat ") else b""
    r.run = run
    r.play_audio("charging.wav", data)
    assert commands[0].startswith("cat > /tmp/vozlab-preview-")
    assert any("aplay -q /tmp/vozlab-preview-" in c for c in commands)
    assert commands[-1].startswith("rm -f /tmp/vozlab-preview-")
    assert not any("/usr/local/voice/charging.wav" in c for c in commands)
