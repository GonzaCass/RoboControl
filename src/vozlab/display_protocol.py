"""AC701 node_display telemetry, LiDAR map decoding, and TCP 8086 control protocol."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
import ipaddress
import math
import socket
import struct
import time

MAX_MESSAGE = 1024 * 1024
MAX_CHUNK = 0xFC00


class DisplayError(ValueError):
    pass


@lru_cache(maxsize=1)
def _crc_table():
    table = []
    for index in range(256):
        value = int(f"{index:08b}"[::-1], 2) << 24
        for _ in range(8):
            value = ((value << 1) ^ (0x04C11DB7 if value & 0x80000000 else 0)) & 0xFFFFFFFF
        table.append(value)
    return tuple(table)


def display_crc(data: bytes | bytearray | memoryview) -> int:
    value = 0xFFFFFFFF
    table = _crc_table()
    for byte in data:
        value = ((value << 8) & 0xFFFFFFFF) ^ table[((value >> 24) ^ byte) & 255]
    return value


@dataclass(frozen=True)
class DisplayState:
    battery: int
    wifi_rssi: int | None
    firmware_mode: int


@dataclass(frozen=True)
class DisplayMapFrame:
    timestamp: str
    battery: int
    charger_connected: bool
    wifi_rssi: int | None
    firmware_mode: int
    firmware_version: str
    width: int
    height: int
    x_min: int
    y_min: int
    charger_x: int
    charger_y: int
    charger_angle: float
    robot_x: int
    robot_y: int
    robot_angle: float
    hit_grid: bytes = b""
    zone_grid: bytes = b""
    beauty_grid: bytes = b""
    carpet_grid: bytes = b""
    route_points: tuple[tuple[float, float], ...] = ()
    clean_zones_count: int = 0
    ban_zones_count: int = 0
    room_ids: tuple[int, ...] = ()


NAV_MODE_LABELS: dict[int, str] = {
    0: "En espera",
    1: "Limpieza total",
    2: "Mapeo rápido",
    3: "Limpieza de bordes",
    4: "Limpieza por zonas",
    5: "Yendo al punto",
    6: "Limpieza por ambientes",
    7: "Volviendo a la base",
    23: "En pausa",
    24: "En espera (Standby)",
    25: "Reanudando limpieza",
    28: "En base · Cargada",
    29: "Cargando en estación",
    30: "Lavando mopas en base",
    31: "Recolectando polvo",
    32: "Secando mopas",
}


def nav_mode_description(mode: int | None, charger_connected: bool = False) -> str:
    if mode is None:
        return "En espera"
    if mode in NAV_MODE_LABELS:
        return NAV_MODE_LABELS[mode]
    if charger_connected:
        return f"En estación (modo {mode})"
    return f"Operativo (modo {mode})"


def decode_rle_grid(buf: bytes | memoryview, expected_cells: int) -> bytes:
    """Decode AC701 RecordCompressDataCnt RLE grid stream into 1-byte-per-cell array."""
    if not buf or expected_cells <= 0:
        return b""
    out = bytearray()
    pos = 0
    limit = len(buf)
    while pos < limit and len(out) < expected_cells:
        b0 = buf[pos]
        nbytes = (b0 & 3) + 1
        val = (b0 >> 2) & 0x0F
        if pos + nbytes > limit:
            break
        raw = int.from_bytes(buf[pos : pos + nbytes], "little")
        run_len = (raw >> 6) + 1
        remaining = expected_cells - len(out)
        if run_len > remaining:
            run_len = remaining
        out.extend([val] * run_len)
        pos += nbytes
    if len(out) < expected_cells:
        out.extend(b"\x00" * (expected_cells - len(out)))
    return bytes(out)


def decode_route_points(route_buf: bytes | memoryview, x_min: int, y_min: int) -> tuple[tuple[float, float], ...]:
    """Decode AC701 RouteDataTranslate trajectory stream into relative (x, y) grid coordinates."""
    if len(route_buf) < 16:
        return ()
    points: list[tuple[float, float]] = []
    pos = 12
    limit = len(route_buf)
    while pos + 4 <= limit:
        word = struct.unpack_from("<I", route_buf, pos)[0]
        cnt = route_buf[pos + 3]
        if word == 0 and cnt == 0:
            break
        ux = (word & 0xFFF) - 2048
        uy = ((word >> 12) & 0xFFF) - 2048
        points.append((640.0 + (ux / 3.2) - x_min, 640.0 + (uy / 3.2) - y_min))
        pos += 4
        for _ in range(cnt):
            if pos + 2 > limit:
                break
            dx, dy = struct.unpack_from("<bb", route_buf, pos)
            pos += 2
            ux += dx
            uy += dy
            points.append((640.0 + (ux / 3.2) - x_min, 640.0 + (uy / 3.2) - y_min))
    return tuple(points)


def parse_map(payload: bytes) -> DisplayState:
    if not 116 <= len(payload) <= MAX_MESSAGE or struct.unpack_from("<I", payload, 4)[0] != len(payload):
        raise DisplayError("Tamaño de telemetría incorrecto.")
    if display_crc(payload[4:]) != struct.unpack_from("<I", payload)[0]:
        raise DisplayError("La telemetría no pasó la verificación CRC.")
    schema = struct.unpack_from("<H", payload, 0x4A)[0]
    resolution = struct.unpack_from("<d", payload, 0x6C)[0]
    if schema != 0x0500 or not math.isclose(resolution, .04, abs_tol=1e-10):
        raise DisplayError("Formato de telemetría aún no reconocido.")
    battery = payload[0x50] & 0x7F
    if battery > 100:
        raise DisplayError("Lectura de batería fuera de rango.")
    rssi = struct.unpack_from("<h", payload, 0x48)[0]
    return DisplayState(battery, rssi if -127 <= rssi <= 0 else None, payload[0x4C] & 0x3F)


def parse_map_frame(payload: bytes) -> DisplayMapFrame:
    """Parse full AC701 kind=13 map, route, room segmentation, and pose frame."""
    state = parse_map(payload)
    ts_raw = payload[0x08:0x20].split(b"\x00", 1)[0]
    timestamp = ts_raw.decode("ascii", errors="ignore").strip()
    s0, s1, s2, s3, s4, s5 = struct.unpack_from("<HHHHHH", payload, 0x20)
    x_min, y_min, charger_x, charger_y, width, height, charger_angle = struct.unpack_from("<iiiiiif", payload, 0x2C)
    charger_connected = bool(payload[0x50] & 0x80)
    fw_major = payload[0x58]
    fw_minor = payload[0x59]
    fw_patch = struct.unpack_from("<H", payload, 0x5A)[0]
    firmware_version = f"{fw_major}.{fw_minor}.{fw_patch}" if fw_major else "2.6.117"
    robot_x, robot_y, robot_angle = struct.unpack_from("<iif", payload, 0x60)

    width = max(0, min(width, 1280))
    height = max(0, min(height, 1280))
    cells = width * height

    view = memoryview(payload)
    off0 = 0x74
    off1 = off0 + s0
    off2 = off1 + s1
    off3 = off2 + s2
    off4 = off3 + s3
    off5 = off4 + s4

    hit_grid = decode_rle_grid(view[off0:off1], cells) if cells and off1 <= len(payload) else b""
    zone_grid = decode_rle_grid(view[off1:off2], cells) if cells and off2 <= len(payload) else b""
    beauty_grid = decode_rle_grid(view[off2:off3], cells) if cells and off3 <= len(payload) else b""
    carpet_grid = decode_rle_grid(view[off3:off4], cells) if cells and off4 <= len(payload) else b""
    route_points = decode_route_points(view[off4:off5], x_min, y_min) if s4 >= 16 and off5 <= len(payload) else ()

    clean_zones = 0
    ban_zones = 0
    if s5 >= 12 and off5 + 12 <= len(payload):
        clean_zones, ban_zones = struct.unpack_from("<HH", payload, off5 + 8)

    rooms = sorted({b for b in beauty_grid if b >= 5}) if beauty_grid else []

    return DisplayMapFrame(
        timestamp=timestamp,
        battery=state.battery,
        charger_connected=charger_connected,
        wifi_rssi=state.wifi_rssi,
        firmware_mode=state.firmware_mode,
        firmware_version=firmware_version,
        width=width,
        height=height,
        x_min=x_min,
        y_min=y_min,
        charger_x=charger_x,
        charger_y=charger_y,
        charger_angle=charger_angle,
        robot_x=robot_x,
        robot_y=robot_y,
        robot_angle=robot_angle,
        hit_grid=hit_grid,
        zone_grid=zone_grid,
        beauty_grid=beauty_grid,
        carpet_grid=carpet_grid,
        route_points=route_points,
        clean_zones_count=clean_zones,
        ban_zones_count=ban_zones,
        room_ids=tuple(rooms),
    )


def _receive_raw_frame(stream, *, timeout=3) -> bytes:
    deadline = time.monotonic() + timeout
    traffic = 0
    message = None
    written = 0

    def exact(size):
        nonlocal traffic
        result = bytearray()
        while len(result) < size:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise DisplayError("El servicio de visualización no envió estado a tiempo.")
            stream.settimeout(remaining)
            part = stream.recv(size - len(result))
            if not part:
                raise DisplayError("El servicio cerró la conexión antes de completar el estado.")
            traffic += len(part)
            if traffic > 4 * MAX_MESSAGE:
                raise DisplayError("La transmisión supera el límite permitido.")
            result.extend(part)
        return bytes(result)

    while time.monotonic() < deadline:
        kind, total, offset, size = struct.unpack("<BIIH", exact(11))
        if not 0 < size <= MAX_CHUNK or not size <= total <= MAX_MESSAGE or offset + size > total:
            raise DisplayError("Cabecera de telemetría no reconocida.")
        chunk = exact(size)
        checksum = struct.unpack("<H", exact(2))[0]
        if checksum != (kind + total + offset + size + sum(chunk)) & 0xFFFF:
            raise DisplayError("La trama no pasó la verificación de integridad.")
        if kind != 13:
            continue
        if offset == 0:
            message, written = bytearray(total), 0
        if message is None or len(message) != total or offset != written:
            raise DisplayError("Fragmentos de telemetría incompletos o desordenados.")
        message[offset : offset + size] = chunk
        written += size
        if written == total:
            return bytes(message)
    raise DisplayError("No llegó una trama de estado compatible.")


def read_stream(stream, *, timeout=3) -> DisplayState:
    return parse_map(_receive_raw_frame(stream, timeout=timeout))


def read_map_stream(stream, *, timeout=3) -> DisplayMapFrame:
    return parse_map_frame(_receive_raw_frame(stream, timeout=timeout))


def read_display(host, *, timeout=3) -> DisplayState:
    address = ipaddress.ip_address(host)
    if address.version != 4 or not address.is_private:
        raise DisplayError("La telemetría requiere una IP de la red local.")
    with socket.create_connection((str(address), 8086), timeout=timeout) as stream:
        # read_stream only receives; no HTTP, commands, authentication or writes.
        return read_stream(stream, timeout=timeout)


def read_display_map(host: str, *, timeout: float = 3.5) -> DisplayMapFrame:
    address = ipaddress.ip_address(host)
    if address.version != 4 or not address.is_private:
        raise DisplayError("El mapa requiere una IP de la red local.")
    with socket.create_connection((str(address), 8086), timeout=timeout) as stream:
        return read_map_stream(stream, timeout=timeout)


# ---------------------------------------------------------------------------
# Outgoing TCP 8086 Command Protocol (SwitchThenRcvUdpData, outer kind = 8)
# ---------------------------------------------------------------------------

def build_outer_frame(inner_payload: bytes, *, kind: int = 8) -> bytes:
    """Wrap an inner command payload in the 11-byte header + 2-byte checksum expected by SocketReceiveFrame."""
    total = len(inner_payload)
    offset = 0
    size = len(inner_payload)
    header = struct.pack("<BIIH", kind, total, offset, size)
    checksum = (kind + total + offset + size + sum(inner_payload)) & 0xFFFF
    return header + inner_payload + struct.pack("<H", checksum)


def build_mode_command(mode_byte: int, *, x_abs: int = 0, y_abs: int = 0) -> bytes:
    """Build cmd_id = 8 mission control frame for node_display."""
    if mode_byte in (1, 2, 10):
        inner = struct.pack("<IIBII", 8, 9, mode_byte, 0, 0)
    elif mode_byte == 13:
        # Fixed point / Go-To target in 1280x1280 absolute grid coordinates
        x_clamped = max(0, min(1279, int(x_abs)))
        y_clamped = max(0, min(1279, int(y_abs)))
        inner = struct.pack("<IIBHHI", 8, 9, 13, x_clamped, y_clamped, 0)
    elif mode_byte in (9, 15, 16, 17):
        inner = struct.pack("<IIB", 8, 1, mode_byte)
    else:
        raise DisplayError(f"Modo de control no soportado: {mode_byte}")
    return build_outer_frame(inner, kind=8)


def build_manual_control_command(dir_code: int) -> bytes:
    """Build cmd_id = 7 manual remote D-Pad frame (0=Left, 1=Right, 2=Back, 3=Forward, 4=Stop)."""
    if not 0 <= dir_code <= 4:
        raise DisplayError("Dirección de control manual fuera de rango.")
    inner = struct.pack("<IIB", 7, 1, dir_code)
    return build_outer_frame(inner, kind=8)


def build_suction_command(level: int) -> bytes:
    """Build cmd_id = 16 suction strength frame (0=Off, 1=Eco, 2=Standard, 3=Turbo, 4=Max)."""
    if not 0 <= level <= 4:
        raise DisplayError("Nivel de succión fuera de rango (0..4).")
    inner = struct.pack("<IIB", 16, 1, level)
    return build_outer_frame(inner, kind=8)


def build_save_map_command() -> bytes:
    """Build cmd_id = 9 save map frame."""
    return build_outer_frame(struct.pack("<II", 9, 0), kind=8)


def build_uds_payload(msg_id: int, args: tuple[int, ...] | list[int] = (), *, parameter_count=1, padded_size=None) -> bytes:
    """Native message header: ID, parameter descriptor, value; followed by extra data.

    The second word is NOT the number of serialized words. Wheel commands use
    descriptor 1 with two additional wheel-speed words; Go-To uses descriptor 3.
    """
    ints = [int(x) for x in args]
    if not 0 < int(msg_id) <= 65535 or len(ints) > 28 or parameter_count not in (1, 3) or any(not -(2**31) <= value < 2**31 for value in ints):
        raise DisplayError("Mensaje IPC fuera de rango.")
    ints = ints or [0]
    payload = struct.pack(f"<II{len(ints)}i", int(msg_id), parameter_count, *ints)
    if padded_size is not None:
        if not len(payload) <= padded_size <= 128:
            raise DisplayError("Tamaño IPC fuera de rango.")
        payload += bytes(padded_size - len(payload))
    return payload


def build_uds_datagram_job(port_id: int, msg_id: int, args: tuple[int, ...] | list[int] = (), *, parameter_count=1, padded_size=None) -> bytes:
    """Build a 112-byte sockaddr_un header + UDS payload for the static ARM32 UDS sender."""
    if not 0 < int(port_id) <= 65535:
        raise DisplayError("Destino IPC fuera de rango.")
    sun_path = f"/tmp/uds{int(port_id)}".encode("ascii")
    sockaddr = struct.pack("<H108sH", 1, sun_path, 0)  # AF_UNIX = 1, 110 bytes + 2 bytes align = 112 bytes
    return sockaddr + build_uds_payload(msg_id, args, parameter_count=parameter_count, padded_size=padded_size)


@lru_cache(maxsize=4)
def arm32_uds_sender_elf(auto_stop_ms=0) -> bytes:
    """Static ARM EABI sender: read stdin fully, sendto(r0..r5), propagate errno."""
    code: list[int | str] = []
    labels = {}
    if auto_stop_ms and not 50 <= auto_stop_ms <= 1000:
        raise DisplayError("Duración de movimiento fuera de rango.")
    def emit(*words): code.extend(words)
    def label(name): labels[name] = len(code)
    emit(0xE24DDC01, 0xE28D4010, 0xE3A08000)  # stack buffer, r4=address, r8=used
    label("read")
    emit(0xE3A00000, 0xE0841008, 0xE26820F0, 0xE3520000, "beq invalid",
         0xE3A07003, 0xEF000000, 0xE3500000, "beq ready", "blt errno",
         0xE0888000, "b read")
    label("ready")
    emit(0xE3580070, "ble invalid", 0xE2488070,
         0xE3A00001, 0xE3A01002, 0xE3A02000, 0xE3007119, 0xEF000000,
         0xE3500000, "blt errno", 0xE1A06000,
         0xE2841070, 0xE1A02008, 0xE3A03000, 0xE3A0506E,
         0xE3007122, 0xEF000000, 0xE3500000, "blt errno",
         0xE1500008, "bne invalid")
    if auto_stop_ms:
        # Robot-side bounded pulse: even if SSH disconnects after sendto,
        # this same process sleeps then sends a native wheel stop (flag 0).
        ns = (auto_stop_ms % 1000) * 1000000
        def mov_half(reg, value, top=False):
            return (0xE3400000 if top else 0xE3000000) | (reg << 12) | ((value & 0xF000) << 4) | (value & 0xFFF)
        emit(0xE3A00000 | (auto_stop_ms // 1000), 0xE58D0000, mov_half(1, ns & 0xFFFF), mov_half(1, ns >> 16, True),
             0xE58D1004, 0xE1A0000D, 0xE3A01000, 0xE3A070A2, 0xEF000000,
             0xE2841070, mov_half(2, 14001), 0xE5812000,
             0xE3A02003, 0xE5812004, 0xE3A02000,
             0xE5812008, 0xE581200C, 0xE5812010, 0xE5812014,
             0xE1A00006, 0xE3A02018, 0xE3A03000, 0xE3007122, 0xEF000000,
             0xE3500000, "blt errno", 0xE3500018, "bne invalid")
    emit(0xE3A00000, "b exit")
    label("invalid")
    emit(0xE3A00016, "b exit")  # EINVAL
    label("errno")
    emit(0xE2600000)  # return -syscall_result; no silent success
    label("exit")
    emit(0xE3A07001, 0xEF000000)
    branches = {"b": 0xEA000000, "beq": 0x0A000000, "bne": 0x1A000000,
                "ble": 0xDA000000, "blt": 0xBA000000}
    for index, word in enumerate(code):
        if isinstance(word, str):
            branch, target = word.split()
            code[index] = branches[branch] | ((labels[target] - index - 2) & 0xFFFFFF)
    instructions = struct.pack("<" + "I" * len(code), *code)
    total_size = 84 + len(instructions)
    header = struct.pack("<16sHHIIIIIHHHHHH",
                         b"\x7fELF\x01\x01\x01\x00" + b"\x00" * 8,
                         2, 40, 1, 0x10054, 52, 0, 0x5000400, 52, 32, 1, 0, 0, 0)
    segment = struct.pack("<IIIIIIII", 1, 0, 0x10000, 0x10000,
                          total_size, total_size, 5, 0x1000)
    return header + segment + instructions


def send_display_command(host: str, frame_bytes: bytes, *, port: int = 8086, timeout: float = 3.0) -> None:
    """Send a framed command packet to node_display on TCP port 8086."""
    address = ipaddress.ip_address(host)
    if address.version != 4 or not address.is_private:
        raise DisplayError("El control requiere una IP privada de la red local.")
    with socket.create_connection((str(address), port), timeout=timeout) as sock:
        # Allow node_display's TcpAcceptNewClient + 30ms loop sleep to enter NetworkRcvData
        try:
            sock.settimeout(0.18)
            sock.recv(4096)
        except OSError:
            pass
        sock.settimeout(timeout)
        sock.sendall(frame_bytes)
        time.sleep(0.12)


@lru_cache(maxsize=1)
def demo_map_frame() -> DisplayMapFrame:
    """Generate a realistic multi-room architectural floorplan and boustrophedon route for Demo mode."""
    w, h = 116, 168
    hit = bytearray(w * h)
    beauty = bytearray(w * h)
    carpet = bytearray(w * h)

    def set_rect(x0, y0, x1, y1, room_id):
        for y in range(max(0, y0), min(h, y1)):
            row = y * w
            for x in range(max(0, x0), min(w, x1)):
                beauty[row + x] = room_id
                hit[row + x] = 1

    def draw_walls(x0, y0, x1, y1):
        for x in range(max(0, x0), min(w, x1)):
            for y in (y0, y1 - 1):
                if 0 <= y < h:
                    beauty[y * w + x] = 1
                    hit[y * w + x] = 4
        for y in range(max(0, y0), min(h, y1)):
            for x in (x0, x1 - 1):
                if 0 <= x < w:
                    beauty[y * w + x] = 1
                    hit[y * w + x] = 4

    # Room 5: Living-Comedor (top-left large room)
    set_rect(8, 10, 68, 92, 5)
    draw_walls(8, 10, 68, 92)

    # Room 6: Cocina (top-right room)
    set_rect(67, 14, 108, 78, 6)
    draw_walls(67, 14, 108, 78)

    # Room 7: Pasillo central
    set_rect(36, 91, 78, 118, 7)
    draw_walls(36, 91, 78, 118)

    # Room 8: Dormitorio Principal (bottom-left)
    set_rect(10, 117, 62, 158, 8)
    draw_walls(10, 117, 62, 158)

    # Room 9: Estudio / Escritorio (bottom-right)
    set_rect(61, 117, 106, 156, 9)
    draw_walls(61, 117, 106, 156)

    # Open doorways between rooms
    for y in range(40, 54):
        beauty[y * w + 67] = 5
        beauty[y * w + 68] = 6
        hit[y * w + 67] = 1
    for x in range(44, 58):
        beauty[91 * w + x] = 5
        beauty[92 * w + x] = 7
        hit[91 * w + x] = 1
    for x in range(40, 54):
        beauty[117 * w + x] = 8
        hit[117 * w + x] = 1
    for x in range(66, 75):
        beauty[117 * w + x] = 9
        hit[117 * w + x] = 1

    # Add realistic furniture obstacles (table + sofa islands + bed)
    draw_walls(22, 32, 46, 56)  # Living table/rug area
    for y in range(28, 60):
        for x in range(18, 50):
            if beauty[y * w + x] != 1:
                carpet[y * w + x] = 1
    draw_walls(12, 128, 38, 148)  # Bed in bedroom

    # Generate realistic zigzag cleaning trajectory starting from dock (10, 24)
    route: list[tuple[float, float]] = [(11.0, 24.0), (16.0, 24.0)]
    for idx, y in enumerate(range(16, 86, 5)):
        xs = range(14, 63, 3) if idx % 2 == 0 else range(62, 13, -3)
        for x in xs:
            if beauty[y * w + x] != 1:
                route.append((float(x), float(y)))
    # Pass through doorway into kitchen
    route.extend([(67.0, 46.0), (74.0, 46.0)])
    for idx, y in enumerate(range(20, 72, 6)):
        xs = range(72, 103, 3) if idx % 2 == 0 else range(102, 71, -3)
        for x in xs:
            if beauty[y * w + x] != 1:
                route.append((float(x), float(y)))
    # Move down to hallway and study
    route.extend([(72.0, 46.0), (60.0, 46.0), (50.0, 95.0), (50.0, 106.0), (70.0, 106.0), (76.0, 128.0), (84.0, 136.0)])

    return DisplayMapFrame(
        timestamp="2026-11-14 19:55:12",
        battery=92,
        charger_connected=False,
        wifi_rssi=-52,
        firmware_mode=1,
        firmware_version="2.6.117",
        width=w,
        height=h,
        x_min=613,
        y_min=448,
        charger_x=10,
        charger_y=24,
        charger_angle=0.0,
        robot_x=84,
        robot_y=136,
        robot_angle=-0.78,
        hit_grid=bytes(hit),
        zone_grid=b"",
        beauty_grid=bytes(beauty),
        carpet_grid=bytes(carpet),
        route_points=tuple(route),
        clean_zones_count=0,
        ban_zones_count=0,
        room_ids=(5, 6, 7, 8, 9),
    )
