"""Stable event order and semantic categories shared across the studio UI."""
from functools import lru_cache
import json
from pathlib import Path

from .catalogues import z1300_catalogue
from .packs import VoicePack

COMMON_EVENTS = (
    "start_clean", "return_to_dock", "robot_stuck", "charging", "auto_empty",
    "startup", "shutdown", "positioning", "locate", "cleaning_complete",
    "pause", "resume_cleaning", "low_battery_return", "charged_resume",
    "positioning_success", "positioning_failed", "dock_failed",
)
PRIORITY = {event: index for index, event in enumerate(COMMON_EVENTS)}

CATEGORIES = (
    ("all", "Todos"),
    ("frequent", "Frecuentes"),
    ("cleaning", "Limpieza"),
    ("power", "Batería y base"),
    ("alerts", "Alertas y sensores"),
    ("system", "Sistema y red"),
)

_POWER_EVENTS = {
    "charging", "return_to_dock", "cancel_dock", "dock_failed", "auto_empty",
    "startup", "shutdown", "low_battery_return", "low_battery_shutdown",
    "low_battery_wait", "charge_before_use", "charged_resume",
    "undock_before_shutdown", "remove_mop_when_charging",
}

_CLEANING_EVENTS = {
    "start_clean", "cleaning_complete", "pause", "resume_cleaning",
    "zone_clean", "mop_clean", "spot_clean", "edge_clean", "square_clean",
    "spiral_clean", "room_clean", "scheduled_cleaning", "start_mapping",
    "mapping_complete", "pause_mapping", "resume_mapping",
    "suction_eco", "suction_standard", "suction_turbo", "suction_max",
    "water_off", "water_low", "water_normal", "water_high",
}

_SYSTEM_EVENTS = {
    "wifi_error", "wifi_setup", "network_connecting", "network_failed",
    "network_connected", "updating", "update_incomplete", "updated_restart",
    "update_failed", "update_requirements", "factory_reset", "volume",
    "locate", "positioning", "positioning_success", "positioning_failed", "new_area",
}


@lru_cache(maxsize=1)
def event_names():
    references = json.loads((Path(__file__).parent / "assets/references.json").read_text(encoding="utf-8"))["sounds"]
    events = {name: entry["event"] for name, entry in references.items()}
    for target, record in z1300_catalogue()["sounds"].items():
        source = record.get("ac701_target")
        if source in events:
            events[target] = events[source]
    return events


def sound_category(name, reference=""):
    event = event_names().get(name, "")
    if event in _CLEANING_EVENTS:
        return "cleaning"
    if event in _POWER_EVENTS:
        return "power"
    if event in _SYSTEM_EVENTS:
        return "system"
    if event:
        return "alerts"
    text = f"{name} {reference}".casefold()
    if any(k in text for k in ("limpi", "clean", "mop", "trap", "agua", "potencia", "mapa", "zone", "spot")):
        return "cleaning"
    if any(k in text for k in ("carg", "bater", "base", "dock", "charge", "power", "encend", "apag")):
        return "power"
    if any(k in text for k in ("wifi", "wi-fi", "red", "net", "actualiz", "update", "volumen", "localiz")):
        return "system"
    return "alerts"


def is_frequent_sound(name):
    return event_names().get(name) in PRIORITY


def sound_order(name, reference=""):
    event = event_names().get(name)
    return PRIORITY.get(event, len(PRIORITY)), reference.casefold(), name.casefold(), name


def ordered_pack(pack):
    return VoicePack(pack.name, sorted(pack.entries, key=lambda e: sound_order(e.target, e.label)), pack.models)

