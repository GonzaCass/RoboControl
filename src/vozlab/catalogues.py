"""Model labels and explicit semantic mappings, never ZIP positional indexes."""
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path

from .models import Snapshot
from .packs import VoicePack, PackEntry


@lru_cache(maxsize=1)
def z1300_catalogue():
    return json.loads((Path(__file__).parent / "assets/z1300.json").read_text(encoding="utf-8"))


def matching_targets(snapshot: Snapshot, source: str) -> list[str]:
    if source in snapshot.sounds:
        return [source]
    if snapshot.device.profile != "gadnic-z1300":
        return []
    return [target for target, record in z1300_catalogue()["sounds"].items()
            if record.get("ac701_target") == source and target in snapshot.sounds]


@dataclass(frozen=True)
class PackAdaptation:
    pack: VoicePack
    notice: str = ""
    omitted_sources: tuple[str, ...] = ()
    untouched_targets: tuple[str, ...] = ()


def adapt_voicepack(pack: VoicePack, snapshot: Snapshot) -> PackAdaptation:
    if snapshot.device.profile != "gadnic-z1300":
        return PackAdaptation(pack)
    writable = {n for n, sound in snapshot.sounds.items()
                if sound.info and sound.info.format.width == 2}
    # Explicit native destinations take priority over translated equivalents.
    entries = {e.target: e for e in pack.entries if e.target in writable}
    used = set(entries)
    for entry in pack.entries:
        for target in matching_targets(snapshot, entry.target):
            if target in writable and target not in entries:
                entries[target] = PackEntry(target, entry.data, entry.label)
                used.add(entry.target)
    omitted = tuple(e.target for e in pack.entries if e.target not in used)
    untouched = tuple(n for n in snapshot.sounds if n not in entries)
    adapted = VoicePack(pack.name, list(entries.values()), ["gadnic-z1300"])
    note = (f"Z1300: {len(entries)} destinos reconocidos; {len(untouched)} audios del robot se conservarán. "
            f"{len(omitted)} audios del pack sin destino compatible se omiten. "
            "Las equivalencias del catálogo son orientativas: revisa los destinos antes de aplicar.")
    return PackAdaptation(adapted, note, omitted, untouched)
