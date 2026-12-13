from dataclasses import replace

import pytest

from vozlab.demo import DemoRemote, tone
from vozlab.models import BackupRequired, VozLabError, digest
from vozlab.service import Library
from vozlab.storage import Store


@pytest.fixture
def library(tmp_path):
    return Library(DemoRemote(), Store(tmp_path))


def test_no_remote_writes_without_verified_original(library):
    name = next(iter(library.snapshot.sounds))
    before = library.remote.read_sound(name)
    with pytest.raises(BackupRequired):
        library.apply({name: tone(99)})
    assert library.remote.read_sound(name) == before


def test_original_survives_multiple_changes_backups_and_reconnect(library):
    name = next(iter(library.snapshot.sounds))
    original = library.remote.read_sound(name)
    library.backup()
    library.apply({name: tone(91)})
    library.backup()
    library.apply({name: tone(92)})
    reconnected = Library(library.remote, library.store)
    assert library.store.modified(reconnected.snapshot, name)
    assert library.store.original(reconnected.snapshot.device, name).data == original
    reconnected.restore(name)
    assert library.remote.read_sound(name) == original
    assert not library.store.modified(reconnected.snapshot, name)
    successful = [e for e in library.store.state(reconnected.snapshot.device)["history"] if e["status"] == "ok"]
    assert [e["action"] for e in successful] == ["backup", "replace", "replace", "restore"]
    assert len(library.store.state(reconnected.snapshot.device)["snapshots"]) == 1


def test_bad_backup_blocks_write(library):
    library.backup()
    name = next(iter(library.snapshot.sounds))
    original = library.remote.read_sound(name)
    entry = library.store.state(library.snapshot.device)["original"][name]
    path = library.store.folder(library.snapshot.device) / "blobs" / entry["sha256"]
    path.write_bytes(b"corrupt")
    with pytest.raises(VozLabError, match="dañado"):
        library.apply({name: tone(91)})
    assert library.remote.read_sound(name) == original


def test_external_change_never_gets_overwritten(library):
    library.backup()
    name = next(iter(library.snapshot.sounds))
    current = tone(80)
    library.remote.sounds[name] = replace(library.remote.sounds[name], data=current)
    with pytest.raises(VozLabError, match="fuera"):
        library.apply({name: tone(81)})
    assert library.remote.read_sound(name) == current


def test_pack_failure_rolls_back_already_committed_and_uncertain_file(library):
    library.backup()
    names = list(library.snapshot.sounds)[:3]
    before = {n: library.remote.read_sound(n) for n in names}
    write = library.remote.write_atomic
    calls = 0

    def fails_after_commit(name, data, expected, mode):
        nonlocal calls
        calls += 1
        write(name, data, expected, mode)
        if calls == 2:
            raise OSError("verification connection lost")

    library.remote.write_atomic = fails_after_commit
    with pytest.raises(VozLabError, match="recuperaron"):
        library.apply({n: tone(90 + i) for i, n in enumerate(names)})
    assert {n: library.remote.read_sound(n) for n in names} == before
    assert library.store.state(library.snapshot.device)["history"][-1]["status"] == "rolled_back"


def test_failed_rollback_is_reported_and_original_remains_available(library):
    library.backup()
    name = next(iter(library.snapshot.sounds))
    before = library.remote.read_sound(name)
    write = library.remote.write_atomic
    calls = 0

    def disconnected(name, data, expected, mode):
        nonlocal calls
        calls += 1
        if calls == 1:
            write(name, data, expected, mode)
        raise OSError("connection lost")

    library.remote.write_atomic = disconnected
    with pytest.raises(VozLabError, match="no se pudo recuperar todo"):
        library.apply({name: tone(88)})
    state = library.store.state(library.snapshot.device)
    assert state["history"][-1]["status"] == "incomplete"
    assert state["history"][-1]["recovery_needed"] == [name]
    assert library.store.original(library.snapshot.device, name).data == before


def test_identity_is_not_tied_to_dhcp_address(library):
    original = library.snapshot.device
    changed_ip = replace(original, host="192.168.1.99")
    assert original.identity == changed_ip.identity
    assert original.identity != replace(original, directory="/usr/local/other").identity


def test_shared_factory_host_key_does_not_merge_different_hardware(library):
    device = library.snapshot.device
    first = replace(device, hardware_id="02:00:00:00:00:01")
    second = replace(device, hardware_id="02:00:00:00:00:02")
    assert first.identity != second.identity


def test_restore_repairs_a_corrupted_current_wav(library):
    library.backup()
    name = next(iter(library.snapshot.sounds))
    original = library.remote.read_sound(name)
    library.remote.sounds[name] = replace(library.remote.sounds[name], data=b"broken")
    library.refresh()
    library.restore(name)
    assert library.remote.read_sound(name) == original
