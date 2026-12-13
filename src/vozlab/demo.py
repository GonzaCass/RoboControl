"""Generated tones only. No recordings or character voices are distributed."""
import io
import json
import math
from pathlib import Path
import struct
import wave

from .models import Device, Snapshot, Sound, VozLabError, digest
from .display_protocol import demo_map_frame
from .device_state import DEFAULT_CONSUMABLES, DEFAULT_ROBOT_SETTINGS


def tone(index: int = 0, duration=.42) -> bytes:
    rate = 11025
    samples = []
    total = int(rate * duration)
    for i in range(total):
        env = min(1, i / 150, (total - i - 1) / 150)
        samples.append(int(6500 * env * math.sin(2 * math.pi * (520 + index * 17) * i / rate)))
    output = io.BytesIO()
    with wave.open(output, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(struct.pack("<" + "h" * total, *samples))
    return output.getvalue()


class DemoRemote:
    def __init__(self):
        refs = json.loads((Path(__file__).parent / "assets/references.json").read_text("utf-8"))["sounds"]
        self.device = Device("Demostración", "DEMO-GENERATED-TONES-v1", "/usr/local/voice", demo=True)
        self.sounds = {name: Sound(name, tone(i, .3 + (i % 5) * .1)) for i, name in enumerate(refs)}
        self.map_frame = demo_map_frame()
        self.consumables = dict(DEFAULT_CONSUMABLES)
        self.robot_settings = dict(DEFAULT_ROBOT_SETTINGS)
        self.volume_level = 94

    def read_library(self):
        return Snapshot(self.device, dict(self.sounds))

    def read_sound(self, name):
        return self.sounds[name].data

    def write_atomic(self, name, data, expected, mode):
        if digest(self.read_sound(name)) != expected:
            raise VozLabError("Cambio externo en la demostración.")
        self.sounds[name] = Sound(name, data, mode)

    def close(self):
        pass
