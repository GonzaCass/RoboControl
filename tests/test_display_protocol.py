from dataclasses import replace
import struct

import pytest

from vozlab.display_protocol import DisplayError, DisplayState, MAX_MESSAGE, display_crc, parse_map, read_stream
from vozlab.device_state import read_state
from vozlab.models import Device


def payload():
    data = bytearray(116)
    struct.pack_into("<I", data, 4, len(data))
    struct.pack_into("<h", data, 0x48, -31)
    struct.pack_into("<H", data, 0x4A, 0x500)
    data[0x4C] = 28
    data[0x50] = 100
    struct.pack_into("<d", data, 0x6C, .04)
    struct.pack_into("<I", data, 0, display_crc(data[4:]))
    return bytes(data)


def frame(data, *, kind=13, offset=0, total=None):
    total = len(data) if total is None else total
    return struct.pack("<BIIH", kind, total, offset, len(data)) + data + struct.pack("<H", (kind + total + offset + len(data) + sum(data)) & 0xFFFF)


class Stream:
    def __init__(self, data): self.data = data
    def settimeout(self, value): assert 0 < value <= 3
    def recv(self, size):
        result, self.data = self.data[:min(size, 5)], self.data[min(size, 5):]
        return result
    def send(self, *args): raise AssertionError("Telemetry must never send commands")
    sendall = send


def test_native_crc_vector_and_status_fields():
    # Independently checked against the firmware's CRC table.
    assert display_crc(b"123456789") == 0x5A747C2B
    assert parse_map(payload()) == DisplayState(100, -31, 28)


def test_passive_stream_handles_tcp_splits_and_fragmented_map_without_sending():
    data = payload()
    stream = Stream(frame(b"lidar", kind=12) + frame(data[:50], total=len(data)) +
                    frame(data[50:], offset=50, total=len(data)))
    assert read_stream(stream) == DisplayState(100, -31, 28)


@pytest.mark.parametrize("kind", ["checksum", "crc", "size", "schema", "sequence", "eof"])
def test_corrupt_unknown_or_oversized_frames_are_rejected(kind):
    data = bytearray(payload())
    if kind == "checksum":
        raw = frame(bytes(data))[:-2] + b"\0\0"
    elif kind == "crc":
        data[0] ^= 1; raw = frame(bytes(data))
    elif kind == "size":
        raw = struct.pack("<BIIH", 13, MAX_MESSAGE + 1, 0, 116)
    elif kind == "schema":
        data[0x4A] = 1
        struct.pack_into("<I", data, 0, display_crc(data[4:]))
        raw = frame(bytes(data))
    elif kind == "sequence":
        raw = frame(bytes(data)[50:], offset=50, total=len(data))
    else:
        raw = frame(bytes(data))[:20]
    with pytest.raises(DisplayError): read_stream(Stream(raw))


def test_state_uses_display_and_falls_back_without_losing_ssh(monkeypatch):
    from vozlab import device_state
    class Remote:
        device = Device("192.168.1.50", "test", "/usr/local/voice")
        def run(self, *args, **kwargs): return b"VOZLAB_STATE_V1\n"
    remote = Remote()
    calls = []
    def display(host):
        calls.append(host)
        return DisplayState(75, -44, 28)
    monkeypatch.setattr(device_state, "read_display", display)
    state = read_state(remote)
    assert state.battery == 75 and state.telemetry_source == "SSH + 8086"
    def offline(host): raise DisplayError("offline")
    monkeypatch.setattr(device_state, "read_display", offline)
    state = read_state(remote)
    assert state.battery is None and state.telemetry_source == "SSH" and state.telemetry_error == "offline"
    remote.device = replace(remote.device, profile="gadnic-z1300")
    assert read_state(remote).telemetry_error == ""
    assert calls == ["192.168.1.50"]


def test_service_inventory_identifies_owners_and_never_sends(monkeypatch):
    from vozlab import service_info
    class Remote:
        device = Device("192.168.1.50", "test", "/usr/local/voice")
        def run(self, *args, **kwargs):
            return b"tcp 0 0 0.0.0.0:8086 0.0.0.0:* LISTEN 1/node_display\ntcp 0 0 0.0.0.0:6668 0.0.0.0:* LISTEN 2/node_tuya\ntcp 0 0 0.0.0.0:12345 0.0.0.0:* LISTEN 3/node_check2\n"
    calls = []
    class Socket:
        def __init__(self, port): self.port = port
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def settimeout(self, value): pass
        def recv(self, size): return b"\r" if self.port == 8086 else b""
        def sendall(self, *args): raise AssertionError("Must not send diagnostic commands")
    def connect(address, timeout):
        calls.append(address)
        return Socket(address[1])
    monkeypatch.setattr(service_info.socket, "create_connection", connect)
    entries = service_info.inspect_services(Remote())
    assert {p for _, p in calls} == {6668, 8086, 12345}
    assert [entry.process for entry in entries] == ["node_tuya", "node_display", "node_check2"]
    assert all(entry.available for entry in entries)


def test_rle_grid_route_decoding_and_command_framing():
    from vozlab.display_protocol import (
        build_manual_control_command,
        build_mode_command,
        build_suction_command,
        decode_rle_grid,
        decode_route_points,
        demo_map_frame,
        parse_map_frame,
    )
    # 1-byte RLE token: val=5 (room 5), run_len=10 -> raw = ((10-1)<<6) | (5<<2) | 1 (2 bytes)
    tok = ((9 << 6) | (5 << 2) | 1).to_bytes(2, "little")
    decoded = decode_rle_grid(tok, 10)
    assert decoded == bytes([5] * 10)

    # Route decoding: 1 segment with start point + 2 deltas
    word = ((2048 + 32) & 0xFFF) | (((2048 + 64) & 0xFFF) << 12) | (2 << 24)
    route_buf = struct.pack("<IIfIbbbb", 20, 0, 12.5, word, 3, -3, 6, 0)
    pts = decode_route_points(route_buf, 600, 600)
    assert len(pts) == 3
    assert round(pts[0][0], 1) == 50.0 and round(pts[0][1], 1) == 60.0

    # Verify demo map frame structure
    dm = demo_map_frame()
    assert dm.width == 116 and dm.height == 168
    assert len(dm.beauty_grid) == 116 * 168
    assert len(dm.route_points) > 50
    assert dm.room_ids == (5, 6, 7, 8, 9)

    # Verify full parse_map_frame on synthetic payload
    raw = bytearray(payload())
    struct.pack_into("<iiiiii", raw, 0x2C, 613, 448, 22, 186, 4, 4)
    struct.pack_into("<I", raw, 0, display_crc(raw[4:]))
    mf = parse_map_frame(bytes(raw))
    assert mf.x_min == 613 and mf.y_min == 448 and mf.charger_x == 22 and mf.width == 4

    # Verify outgoing TCP 8086 command frames (outer kind = 8 + valid 16-bit checksum)
    for pkt in (
        build_mode_command(1),
        build_mode_command(9),
        build_mode_command(13, x_abs=650, y_abs=510),
        build_manual_control_command(3),
        build_suction_command(4),
    ):
        kind, total, offset, size = struct.unpack_from("<BIIH", pkt, 0)
        assert kind == 8 and offset == 0 and total == size
        inner = pkt[11 : 11 + size]
        chk = struct.unpack_from("<H", pkt, 11 + size)[0]
        assert chk == (kind + total + offset + size + sum(inner)) & 0xFFFF


def test_uds_native_wheel_and_master_packet_vectors():
    from vozlab.display_protocol import build_uds_payload, build_uds_datagram_job, arm32_uds_sender_elf
    # Reference: node_display 2.6.117, manual dispatcher 0x23900 and master dispatcher 0x23db4.
    assert build_uds_payload(14004, [1, 230, 230]) == struct.pack("<IIiii", 14004, 1, 1, 230, 230)
    assert build_uds_payload(14001, [1, 0, 0]) == struct.pack("<IIiii", 14001, 1, 1, 0, 0)
    assert build_uds_payload(15002, [24, 0, 0, 0], padded_size=24) == struct.pack("<IIiiii", 15002, 1, 24, 0, 0, 0)
    assert build_uds_payload(15002, [5, 650, 510, 0], parameter_count=3, padded_size=24) == struct.pack("<IIiiii", 15002, 3, 5, 650, 510, 0)
    job = build_uds_datagram_job(40601, 14004, [1, 230, 230])
    assert job[2:15] == b"/tmp/uds40601" and len(job) == 132
    elf = arm32_uds_sender_elf()
    assert elf[:4] == b"\x7fELF" and struct.unpack_from("<I", elf, 68)[0] == len(elf)
