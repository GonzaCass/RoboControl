"""SSH health, kernel battery telemetry, mixer levels, Tuya config state, and robot commands."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
import json
import math
import re
import shlex
import threading
import uuid

from .models import VozLabError
from .display_protocol import (
    DisplayError,
    DisplayMapFrame,
    arm32_uds_sender_elf,
    build_manual_control_command,
    build_mode_command,
    build_save_map_command,
    build_suction_command,
    build_uds_datagram_job,
    demo_map_frame,
    nav_mode_description,
    read_display,
    read_display_map,
    send_display_command,
)


DEFAULT_CONSUMABLES: dict[str, float] = {
    "edge_brush": 84.0,
    "roll_brush": 92.0,
    "filter": 84.0,
    "mop_rag": 85.0,
    "dust_bag": 94.0,
    "cleaning_solution": 90.0,
}

DEFAULT_ROBOT_SETTINGS: dict[str, int] = {
    "suction_model": 2,
    "cistern": 2,
    "clean_work_mode": 0,
    "dust_collection_num": 1,
    "auto_boost": 1,
    "carpet_clean_prefer": 1,
    "carpet_evasion": 0,
    "ultrasound": 1,
    "mop_wash_switch": 1,
    "hot_water_switch": 1,
    "dry_switch": 1,
    "mop_dry": 2,
    "use_cleaning_solution": 1,
    "switch_disturb": 0,
    "sound_switch": 1,
}


@dataclass(frozen=True)
class RobotState:
    checked_at: str
    battery: int | None = None
    activity: str | None = None
    volume: int | None = None
    volume_control: str = ""
    volume_range: int = 0
    app_volume: int | None = None
    wifi_rssi: int | None = None
    firmware_mode: int | None = None
    telemetry_source: str = "SSH"
    telemetry_error: str = ""
    map_frame: DisplayMapFrame | None = None
    clean_area_total_m2: int = 0
    clean_count_total: int = 0
    clean_time_total_min: int = 0
    consumables: dict[str, float] = field(default_factory=dict)
    robot_settings: dict[str, int] = field(default_factory=dict)
    firmware_version: str = ""


def parse_tuya_config(raw_json: str) -> tuple[int, int, int, dict[str, float], dict[str, int]]:
    """Extract non-sensitive operational counters, consumables, and robot toggles from config_info.log."""
    if not raw_json or not raw_json.strip():
        return 0, 0, 0, {}, {}
    try:
        data = json.loads(raw_json.strip())
    except Exception:
        return 0, 0, 0, {}, {}
    if not isinstance(data, dict):
        return 0, 0, 0, {}, {}
    area = int(data.get("clean_area_total", 0) or 0)
    count = int(data.get("clean_count_total", 0) or 0)
    time_min = int(data.get("clean_time_total", 0) or 0)
    cons_raw = data.get("consumables_residual", {})
    consumables: dict[str, float] = {}
    if isinstance(cons_raw, dict):
        for k in ("edge_brush", "roll_brush", "filter", "mop_rag", "dust_bag", "cleaning_solution"):
            if k in cons_raw and isinstance(cons_raw[k], (int, float)):
                consumables[k] = round(max(0.0, min(100.0, float(cons_raw[k]))), 1)

    settings: dict[str, int] = {}
    for k in DEFAULT_ROBOT_SETTINGS:
        if k in data and isinstance(data[k], (int, float)):
            settings[k] = int(data[k])
    return area, count, time_min, consumables, settings


def parse_state(text, profile):
    if "VOZLAB_STATE_V1" not in text:
        raise VozLabError("La aspiradora no devolvió un estado válido.")
    battery = re.search(r"^BATTERY=(\d{1,3})$", text, re.M)
    value = int(battery[1]) if battery else None
    if value is not None and not 0 <= value <= 100:
        value = None
    charging = re.search(r"^POWER=(Charging|Full)$", text, re.M)
    activity = ("Cargando" if charging[1] == "Charging" else "Carga completa") if charging else None
    controls = ("LINEOUT volume",) if profile == "gadnic-ac701" else ("Master", "Speaker")
    volume, control, span = None, "", 0
    for name in controls:
        match = re.search(r"Simple mixer control '" + re.escape(name) + r"',0\n(.*?)(?=Simple mixer control |\Z)", text, re.S)
        if not match:
            continue
        body = match[1]
        limits = re.search(r"Limits: (?:Playback )?(\d+) - (\d+)", body)
        levels = re.findall(r"\[(\d{1,3})%\]", body)
        if limits and levels and "Playback channels:" in body and (profile == "gadnic-ac701" or "pvolume" in body):
            span = int(limits[2]) - int(limits[1])
            if span > 0:
                volume, control = min(100, int(levels[0])), name
                break
    app = re.search(r"^APP_VOLUME=(\d{1,3})$", text, re.M)
    app_volume = int(app[1]) if app and 0 <= int(app[1]) <= 100 else None

    tuya_match = re.search(r"^TUYA_CONFIG=(.+)$", text, re.M)
    area, count, time_min, consumables, settings = (
        parse_tuya_config(tuya_match[1]) if tuya_match else (0, 0, 0, {}, {})
    )

    return RobotState(
        datetime.now(timezone.utc).isoformat(timespec="seconds"),
        value,
        activity,
        volume,
        control,
        span,
        app_volume,
        clean_area_total_m2=area,
        clean_count_total=count,
        clean_time_total_min=time_min,
        consumables=consumables,
        robot_settings=settings,
    )


def demo_robot_state(remote=None) -> RobotState:
    """Return a rich simulated state for Demo mode, reflecting any interactive changes made in the UI."""
    frame = getattr(remote, "map_frame", None) or demo_map_frame()
    settings = dict(DEFAULT_ROBOT_SETTINGS)
    if remote is not None and hasattr(remote, "robot_settings"):
        settings.update(remote.robot_settings)
    consumables = dict(DEFAULT_CONSUMABLES)
    if remote is not None and hasattr(remote, "consumables"):
        consumables.update(remote.consumables)
    vol = getattr(remote, "volume_level", 94)
    return RobotState(
        checked_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        battery=frame.battery,
        activity=nav_mode_description(frame.firmware_mode, frame.charger_connected),
        volume=vol,
        volume_control="LINEOUT volume",
        volume_range=31,
        app_volume=100,
        wifi_rssi=frame.wifi_rssi,
        firmware_mode=frame.firmware_mode,
        telemetry_source="Simulación activa (Demo)",
        map_frame=frame,
        clean_area_total_m2=2489,
        clean_count_total=244,
        clean_time_total_min=4338,
        consumables=consumables,
        robot_settings=settings,
        firmware_version=frame.firmware_version,
    )


def read_state(remote):
    if getattr(remote.device, "demo", False) and not hasattr(remote, "run"):
        return demo_robot_state(remote)
    script = (
        'printf "VOZLAB_STATE_V1\\n"\n'
        'for p in /sys/class/power_supply/*; do\n'
        '  [ -r "$p/type" ] && [ "$(cat "$p/type")" = Battery ] || continue\n'
        '  if [ -r "$p/capacity" ]; then printf "BATTERY="; cat "$p/capacity"; printf "\\n"; fi\n'
        '  if [ -r "$p/status" ]; then printf "POWER="; cat "$p/status"; printf "\\n"; fi\n'
        '  break\n'
        'done\n'
        'if command -v amixer >/dev/null 2>&1; then amixer -c 0 scontents 2>/dev/null; fi\n'
    )
    if remote.device.profile == "gadnic-ac701":
        script += (
            'if [ -r /usr/local/tuya/volume_info.log ]; then printf "\\nAPP_VOLUME="; cat /usr/local/tuya/volume_info.log; printf "\\n"; fi\n'
            'if [ -r /usr/local/tuya/config_info.log ]; then printf "\\nTUYA_CONFIG="; tr -d "\\r\\n" < /usr/local/tuya/config_info.log; printf "\\n"; fi\n'
        )
    state = parse_state(remote.run(script + "true", limit=32768, timeout=6).decode("utf-8", errors="replace"), remote.device.profile)
    if remote.device.profile == "gadnic-ac701" and not remote.device.demo:
        try:
            data = read_display(remote.device.host)
            state = replace(
                state,
                battery=data.battery,
                wifi_rssi=data.wifi_rssi,
                firmware_mode=data.firmware_mode,
                activity=state.activity or f"Modo firmware {data.firmware_mode}",
                telemetry_source="SSH + 8086",
            )
            try:
                map_frame = read_display_map(remote.device.host, timeout=2.5)
                state = replace(
                    state,
                    map_frame=map_frame,
                    firmware_version=map_frame.firmware_version,
                    activity=state.activity or f"Modo firmware {map_frame.firmware_mode}",
                )
            except (OSError, ValueError):
                pass
        except (OSError, ValueError) as exc:
            state = replace(state, telemetry_error=str(exc))
    return state


def set_volume(remote, percent):
    if type(percent) is not int or not 0 <= percent <= 100:
        raise VozLabError("El volumen debe estar entre 0 y 100%.")
    if getattr(remote.device, "demo", False) and not hasattr(remote, "run"):
        remote.volume_level = percent
        return demo_robot_state(remote)
    before = read_state(remote)
    if not before.volume_control:
        raise VozLabError("Este firmware no tiene un control de volumen compatible. Puedes aumentar el nivel de los archivos.")
    remote.run("amixer -c 0 sset " + shlex.quote(before.volume_control) + f" {percent}%", limit=8192, timeout=6)
    after = read_state(remote)
    if after.volume is None or abs(after.volume - percent) > math.ceil(100 / before.volume_range):
        raise VozLabError("No se pudo confirmar el nuevo volumen. Actualiza el estado antes de volver a intentarlo.")
    return after


def execute_robot_command(remote, action: str, **kwargs) -> str:
    """Send supported AC701 commands through SSH IPC, or update the offline demo."""
    is_demo = getattr(remote.device, "demo", False)

    if is_demo:
        frame = getattr(remote, "map_frame", None) or demo_map_frame()
        if not hasattr(remote, "robot_settings"):
            remote.robot_settings = dict(DEFAULT_ROBOT_SETTINGS)
        if not hasattr(remote, "consumables"):
            remote.consumables = dict(DEFAULT_CONSUMABLES)

        if action == "mode":
            mode_byte = int(kwargs.get("mode", 1))
            mode_map = {1: 1, 2: 2, 9: 7, 10: 6, 13: 5, 15: 23, 16: 24, 17: 25}
            new_fw_mode = mode_map.get(mode_byte, mode_byte)
            rx, ry = frame.robot_x, frame.robot_y
            route = list(frame.route_points)
            if mode_byte == 13:
                tx = int(kwargs.get("x_rel", rx))
                ty = int(kwargs.get("y_rel", ry))
                route.append((float(tx), float(ty)))
                rx, ry = tx, ty
            elif mode_byte == 9:
                rx, ry = frame.charger_x, frame.charger_y
            remote.map_frame = replace(
                frame,
                firmware_mode=new_fw_mode,
                charger_connected=(mode_byte == 9),
                robot_x=rx,
                robot_y=ry,
                route_points=tuple(route),
            )
            return f"Orden enviada (Demo): {nav_mode_description(new_fw_mode, mode_byte == 9)}"

        if action == "manual":
            d = int(kwargs.get("dir_code", 4))
            dx_dy = {0: (-2, 0), 1: (2, 0), 2: (0, 2), 3: (0, -2), 4: (0, 0)}
            dx, dy = dx_dy.get(d, (0, 0))
            nx = max(4, min(frame.width - 5, frame.robot_x + dx))
            ny = max(4, min(frame.height - 5, frame.robot_y + dy))
            angle_map = {0: 3.14, 1: 0.0, 2: 1.57, 3: -1.57, 4: frame.robot_angle}
            route = list(frame.route_points)
            if (nx, ny) != (frame.robot_x, frame.robot_y):
                route.append((float(nx), float(ny)))
            remote.map_frame = replace(frame, robot_x=nx, robot_y=ny, robot_angle=angle_map.get(d, 0.0), route_points=tuple(route))
            names = {0: "Giro izquierda", 1: "Giro derecha", 2: "Retroceso", 3: "Avance directo", 4: "Detención inmediata"}
            return f"Control manual (Demo): {names.get(d, 'Stop')}"

        if action == "suction":
            lvl = int(kwargs.get("level", 2))
            remote.robot_settings["suction_model"] = lvl
            labels = {0: "Silencioso / Apagado", 1: "Eco", 2: "Estándar", 3: "Turbo", 4: "Máximo"}
            return f"Potencia de succión ajustada a {labels.get(lvl, str(lvl))}."

        if action == "cistern":
            lvl = int(kwargs.get("level", 2))
            remote.robot_settings["cistern"] = lvl
            labels = {0: "Seco (0)", 1: "Bajo (1)", 2: "Medio (2)", 3: "Alto (3)"}
            return f"Caudal de agua ajustado a {labels.get(lvl, str(lvl))}."

        if action == "work_mode":
            wm = int(kwargs.get("mode", 0))
            remote.robot_settings["clean_work_mode"] = wm
            labels = {0: "Barrer y fregar", 1: "Solo barrer", 2: "Solo fregar"}
            return f"Modo de trabajo ajustado a: {labels.get(wm, str(wm))}."

        if action == "setting":
            key = str(kwargs["key"])
            val = int(kwargs["value"])
            remote.robot_settings[key] = val
            return f"Ajuste actualizado ({key} = {'Activo' if val else 'Inactivo'})."

        if action == "reset_consumable":
            key = str(kwargs["key"])
            remote.consumables[key] = 100.0
            return f"Contador de vida útil reiniciado al 100% ({key})."

        if action == "station":
            op = str(kwargs.get("op", "wash"))
            op_modes = {"wash": (30, "Lavado de mopas en estación iniciado."), "dry": (32, "Secado térmico de mopas iniciado."), "dust": (31, "Vaciado automático de polvo iniciado.")}
            m_code, msg = op_modes.get(op, (28, "Orden enviada a estación base."))
            remote.map_frame = replace(frame, firmware_mode=m_code, charger_connected=True)
            return msg

        if action == "locate":
            return "Emitiendo aviso acústico de localización en la aspiradora (Demo)."

        if action == "save_map":
            return "Mapa LiDAR actual guardado en la memoria permanente del robot."

        raise VozLabError(f"Acción no reconocida: {action}")

    if remote.device.profile != "gadnic-ac701":
        raise VozLabError("Los comandos de control todavía no están validados para este modelo.")
    if action not in ("mode", "manual", "suction", "locate"):
        raise VozLabError("Lectura disponible, pero la orden de modificación de esta función todavía no está validada.")

    # Send exactly once through SSH IPC. A TCP write is not a fallback acknowledgement.
    if action == "mode":
        mode_byte = int(kwargs.get("mode", 1))
        x_abs = int(kwargs.get("x_abs", 0))
        y_abs = int(kwargs.get("y_abs", 0))
        modes = {1: 1, 2: 2, 9: 7, 10: 6, 13: 5, 15: 23, 16: 24, 17: 25}
        if mode_byte not in modes:
            raise VozLabError("Modo de misión no soportado.")
        if mode_byte == 13 and not (0 <= x_abs <= 1279 and 0 <= y_abs <= 1279):
            raise VozLabError("El destino queda fuera del mapa admitido.")
        values = [modes[mode_byte], x_abs, y_abs, 0] if mode_byte == 13 else [modes[mode_byte], 0, 0, 0]
        _send_uds_commands(remote, [(40702, 16007, [-1], 1, 16),
                                    (40707, 16007, [-1], 1, 16),
                                    (40602, 15002, values, 3 if mode_byte == 13 else 1, 24)])
        return "Orden de misión enviada por IPC. La ejecución se comprueba en el estado del robot."

    if action == "manual":
        dir_code = int(kwargs.get("dir_code", 4))
        if not 0 <= dir_code <= 4:
            raise DisplayError("Dirección de control manual fuera de rango.")
        if dir_code == 4:
            cancel = getattr(remote, "_manual_cancel", None)
            if cancel is not None:
                cancel.set()
            uds_pkts = _manual_stop_packets()
            repeat_last = 1
        else:
            vel_map = {
                0: (14002, [1, -140, 140]),   # Turn Left
                1: (14003, [1, 140, -140]),   # Turn Right
                2: (14005, [1, -140, -140]),  # Backward
                3: (14004, [1, 230, 230]),    # Forward
            }
            cmd_id, vel_args = vel_map[dir_code]
            # This AC701's Tuya service runs without -rccc. Its wheel value is
            # zero (non-continuous mode), unlike the display's hard-coded one.
            vel_args[0] = 0
            wheel_packet = (40601, cmd_id, vel_args, 3, 24)
            # Tuya remote.cpp: wheels, navigation and charge must agree that
            # manual control owns the drive. The display dispatcher alone omits it.
            uds_pkts = [(40602, 15002, [24, 0, 0, 0], 1, 24),
                        (40702, 16007, [1], 1, 16),
                        (40707, 16007, [1], 1, 16)]
        if dir_code == 4:
            _send_uds_commands(remote, uds_pkts)
        else:
            cancel = threading.Event()
            remote._manual_cancel = cancel
            try:
                _send_uds_commands(remote, uds_pkts, cancel=cancel)
                _send_uds_commands(remote, [wheel_packet], cancel=cancel, auto_stop_ms=500)
            finally:
                try:
                    _send_uds_commands(remote, _manual_stop_packets())
                except Exception as exc:
                    raise VozLabError("No se pudo entregar la detención del movimiento manual. " + str(exc)) from exc
                finally:
                    if getattr(remote, "_manual_cancel", None) is cancel:
                        del remote._manual_cancel
        names = {0: "Giro izquierda", 1: "Giro derecha", 2: "Retroceso", 3: "Avance", 4: "Detener"}
        return f"Orden de control manual enviada: {names[dir_code]}."

    if action == "suction":
        level = int(kwargs.get("level", 2))
        if not 0 <= level <= 4:
            raise VozLabError("Nivel de succión fuera de rango (0..4).")
        _send_uds_commands(remote, [(40605, 15004, [level], 1, 21)])
        return f"Solicitud de succión nivel {level} enviada."

    if action == "locate":
        remote.play_audio("我在这里.wav")
        return "Aviso de localización reproducido."

    raise VozLabError(f"Acción no soportada: {action}")


def _manual_stop_packets():
    # Tuya's complete stop: wheel flag 0, then release both manual owners.
    # Dock departure can trigger firmware crash-break-charge recovery afterwards;
    # do not promise that IPC delivery keeps the robot away from the dock.
    return [(40601, 14001, [0, 0, 0], 3, 24),
            (40702, 16007, [-1], 1, 16), (40707, 16007, [-1], 1, 16),
            ]


def _send_uds_commands(
    remote,
    packets: list[tuple[int, int, list[int]]],
    *,
    repeat_last: int = 1,
    cancel: threading.Event | None = None,
    auto_stop_ms: int = 0,
) -> bool:
    """Upload bytes over SSH stdin, verify the helper and propagate every send failure."""
    if not packets or not hasattr(remote, "upload_bytes"):
        raise VozLabError("La conexión no admite el envío binario necesario para controlar el robot.")
    if not 1 <= repeat_last <= 10:
        raise VozLabError("Repetición IPC fuera de rango.")
    jobs = []
    for packet in packets:
        port_id, msg_id, args = packet[:3]
        jobs.append(build_uds_datagram_job(port_id, msg_id, args,
                                          parameter_count=packet[3] if len(packet) > 3 else 1,
                                          padded_size=packet[4] if len(packet) > 4 else None))
    helper = "/tmp/robocontrol-uds-" + uuid.uuid4().hex
    if auto_stop_ms and (len(packets) != 1 or packets[0][0] != 40601 or packets[0][1] not in (14002, 14003, 14004, 14005)):
        raise VozLabError("La detención automática solo admite un movimiento de ruedas.")
    binary = arm32_uds_sender_elf(auto_stop_ms)
    try:
        remote.upload_bytes("cat > " + helper, binary, 6)
        if remote.run("cat " + helper, limit=4096, timeout=5) != binary:
            raise VozLabError("El auxiliar de control no pasó la verificación de transferencia.")
        remote.run("chmod 700 " + helper, limit=4096, timeout=5)
        for index, job in enumerate(jobs):
            for repetition in range(repeat_last if index == len(jobs) - 1 else 1):
                if cancel is not None and cancel.is_set():
                    return True
                remote.upload_bytes(helper, job, 6)
                if index == len(jobs) - 1 and repetition + 1 < repeat_last:
                    (cancel or threading.Event()).wait(.12)
        return True
    except Exception as exc:
        raise VozLabError("No se pudo entregar la orden por IPC. " + str(exc)) from exc
    finally:
        try: remote.run("rm -f " + helper, limit=4096, timeout=5)
        except Exception: pass

