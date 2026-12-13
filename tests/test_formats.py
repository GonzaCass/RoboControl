import io
import json
import shlex
import tarfile
import zipfile

import pytest

from vozlab.audio import convert_audio
from vozlab.demo import tone
from vozlab.models import AudioFormat, Sound, VozLabError, digest, inspect_wav, valid_filename, valid_remote_dir
from vozlab.packs import read_pack, write_pack
from vozlab.remote import ConnectionOptions, SSHRemote, read_audio_tar


def test_convert_input_and_reject_long_audio(tmp_path):
    source = tmp_path / "input.wav"
    source.write_bytes(tone(1))
    data = convert_audio(source, AudioFormat(16000, 1, 2))
    assert inspect_wav(data).format == AudioFormat(16000, 1, 2)
    source.write_bytes(tone(1, duration=31.5))
    with pytest.raises(VozLabError, match="30 segundos"):
        convert_audio(source, AudioFormat(11025, 1, 2))


def test_pack_roundtrip_unicode_and_labels(tmp_path):
    sounds = [Sound("充电中.wav", tone(1)), Sound("我在这里.wav", tone(2))]
    path = tmp_path / "voices.zip"
    write_pack(path, "Mis sonidos", sounds, {"充电中.wav": "Cargando"}, "gadnic-ac701")
    pack = read_pack(path)
    assert pack.name == "Mis sonidos"
    assert [(e.target, e.data) for e in pack.entries] == [(s.name, s.data) for s in sounds]
    assert pack.entries[0].label == "Cargando"


def create_pack(path, *, target="charging.wav", sha=None, extra=None):
    data = tone(1)
    manifest = {"kind": "vozlab-voice-pack", "schema_version": 1, "name": "Test", "files": [
        {"target": target, "file": "audio/0.wav", "sha256": sha or digest(data)}]}
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("manifest.json", json.dumps(manifest))
        z.writestr("audio/0.wav", data)
        if extra:
            # ZipInfo normally normalizes Windows backslashes on this OS.
            # Preserve the untrusted name exactly as an external ZIP can.
            info = zipfile.ZipInfo("placeholder")
            info.filename = extra
            z.writestr(info, b"no")


@pytest.mark.parametrize("target", ["../charging.wav", "/etc/passwd.wav", "a\\b.wav", "a\n.wav"])
def test_pack_rejects_unsafe_target(tmp_path, target):
    path = tmp_path / "bad.zip"
    create_pack(path, target=target)
    with pytest.raises(VozLabError):
        read_pack(path)


@pytest.mark.parametrize("extra", ["../../escape", "C:/outside", "audio\\..\\escape.wav"])
def test_pack_never_extracts_unsafe_members(tmp_path, extra):
    path = tmp_path / "bad.zip"
    create_pack(path, extra=extra)
    with pytest.raises(VozLabError):
        read_pack(path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["bad.zip"]


def test_bad_sha_is_rejected(tmp_path):
    path = tmp_path / "bad.zip"
    create_pack(path, sha="0" * 64)
    with pytest.raises(VozLabError, match="huella"):
        read_pack(path)


def test_legacy_list_manifest_has_readable_error(tmp_path):
    path = tmp_path / "legacy.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("manifest.json", json.dumps([{"filename": "charging.wav"}]))
    with pytest.raises(VozLabError, match="pack VozLab v1"):
        read_pack(path)


def test_tar_ignores_symlinks_and_nested_files():
    content = io.BytesIO()
    with tarfile.open(fileobj=content, mode="w") as archive:
        for name, data in [("./充电中.wav", tone(1)), ("nested/secret.wav", b"not audio")]:
            info = tarfile.TarInfo(name); info.size = len(data); info.mode = 0o755
            archive.addfile(info, io.BytesIO(data))
        symlink = tarfile.TarInfo("leak.wav"); symlink.type = tarfile.SYMTYPE; symlink.linkname = "/etc/passwd"
        archive.addfile(symlink)
    library = read_audio_tar(content.getvalue())
    assert list(library) == ["充电中.wav"]


def test_credentials_are_not_in_repr_and_shell_names_are_quoted():
    assert "super-secret" not in repr(ConnectionOptions("192.168.1.2", password="super-secret"))
    remote = SSHRemote(None, __import__('vozlab.models', fromlist=['Device']).Device("host", "key", "/usr/local/voice"))
    commands = []
    remote.run = lambda command, **kwargs: commands.append(command) or b"audio"
    name = "x'; touch malicious.wav"
    remote.read_sound(name)
    assert commands == ["cat " + shlex.quote("/usr/local/voice/" + name)]


@pytest.mark.parametrize("path", ["/", "/etc/voices", "/dev/audio", "/usr/../etc", "relative"])
def test_dangerous_voice_roots_rejected(path):
    with pytest.raises(VozLabError):
        valid_remote_dir(path)
