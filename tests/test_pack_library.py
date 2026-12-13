import json
from pathlib import Path
import sys
import zipfile

from vozlab.demo import tone
from vozlab.models import Sound
from vozlab.packs import write_pack
from vozlab.pack_library import index_voicepacks, voicepacks_directory


def test_frozen_pack_folder_follows_executable_not_working_directory(tmp_path, monkeypatch):
    executable = tmp_path / "App" / "VozLab.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.chdir(tmp_path)
    assert voicepacks_directory() == executable.parent / "voicepacks"


def test_index_isolates_invalid_packs_and_does_not_read_audio(tmp_path):
    write_pack(tmp_path / "good.vozlab.zip", "Good", [Sound("charging.wav", tone(1))], {}, "gadnic-ac701")
    (tmp_path / "broken.zip").write_bytes(b"not zip")
    with zipfile.ZipFile(tmp_path / "bad-name.zip", "w") as archive:
        archive.writestr("manifest.json", json.dumps({"kind": "vozlab-voice-pack", "schema_version": 1,
                                                    "name": 42, "files": [{}]}))
    # Metadata can be indexed without decompressing a pack's audio payload.
    with zipfile.ZipFile(tmp_path / "metadata.zip", "w") as archive:
        archive.writestr("manifest.json", json.dumps({"kind": "vozlab-voice-pack", "schema_version": 1,
                                                    "name": "Metadata", "files": [{}]}))
    (tmp_path / "ignore.wav").write_bytes(b"ignored")
    entries = index_voicepacks(tmp_path)
    assert len(entries) == 4
    assert {e.name for e in entries if not e.error} == {"Good", "Metadata"}
    assert len([e for e in entries if e.error]) == 2


def test_empty_pack_folder_is_created(tmp_path):
    folder = tmp_path / "voicepacks"
    assert index_voicepacks(folder) == []
    assert folder.is_dir()
