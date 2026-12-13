from dataclasses import replace
import io
import struct
import wave

from vozlab.catalogues import adapt_voicepack, z1300_catalogue
from vozlab.demo import DemoRemote
from vozlab.models import Sound
from vozlab.packs import PackEntry, VoicePack
from vozlab.service import Library
from vozlab.storage import Store


def z1300_library(path):
    remote = DemoRemote()
    remote.device = replace(remote.device, profile="gadnic-z1300", directory="/usr/default")
    sounds = {}
    for i, (name, item) in enumerate(z1300_catalogue()["sounds"].items()):
        fmt = item["format"]
        stream = io.BytesIO()
        with wave.open(stream, "wb") as audio:
            audio.setnchannels(fmt["channels"]); audio.setsampwidth(2); audio.setframerate(fmt["rate"])
            audio.writeframes(struct.pack("<h", 200 + i) * (fmt["rate"] // 5) * fmt["channels"])
        sounds[name] = Sound(name, stream.getvalue())
    remote.sounds = sounds
    return Library(remote, Store(path))


def ac701_pack():
    original = DemoRemote().read_library()
    # Reverse the source order to prove no audio/0031.wav index is used.
    return VoicePack("Test AC701", [PackEntry(n, s.data) for n, s in reversed(list(original.sounds.items()))], ["gadnic-ac701"])


def test_catalogue_maps_31_sources_to_32_destinations_and_preserves_31(tmp_path):
    library = z1300_library(tmp_path)
    assert len(library.snapshot.sounds) == 63
    adapted = adapt_voicepack(ac701_pack(), library.snapshot)
    assert len(adapted.pack.entries) == 32
    assert len(adapted.omitted_sources) == 53
    assert len(adapted.untouched_targets) == 31
    entries = {e.target: e for e in adapted.pack.entries}
    assert entries["in_relocation.wav"].data == entries["relocaling.wav"].data
    source = next(e for e in ac701_pack().entries if e.target == "充电中.wav")
    assert entries["charging.wav"].data == source.data
    assert "appoint_cancel.wav" not in entries
    assert library.store.label(library.snapshot.device, "charging.wav") == "Cargando batería"


def test_native_target_takes_priority_and_missing_remote_file_is_not_created(tmp_path):
    library = z1300_library(tmp_path)
    pack = ac701_pack()
    native = PackEntry("charging.wav", library.snapshot.sounds["charging.wav"].data, "Native")
    mixed = VoicePack(pack.name, pack.entries + [native], pack.models)
    adapted = adapt_voicepack(mixed, library.snapshot)
    assert next(e for e in adapted.pack.entries if e.target == "charging.wav").data == native.data
    del library.remote.sounds["charging.wav"]
    library.refresh()
    assert all(e.target != "charging.wav" for e in adapt_voicepack(pack, library.snapshot).pack.entries)
