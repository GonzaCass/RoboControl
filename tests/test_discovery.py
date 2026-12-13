import sys
from types import SimpleNamespace

from vozlab import discovery
from vozlab.models import Candidate


def test_identity_hints_do_not_claim_confirmed_model():
    candidate = discovery.describe_candidate("192.168.1.50", {
        "productKey": "jzaunxap54o7v8hc", "gwId": "example-device", "version": "3.3"
    }, b"SSH-2.0-OpenSSH_8.1\r\n")
    assert candidate.profile == "gadnic-ac701"
    assert "Posible" in candidate.description
    assert "example-device" in candidate.description
    assert "3.3" in candidate.description
    assert "OpenSSH_8.1" in candidate.description


def test_auto_selection_requires_one_best_hint():
    ssh = Candidate("192.168.1.2", "SSH")
    tuya = Candidate("192.168.1.3", "Tuya", confidence=1)
    known = Candidate("192.168.1.4", "Possible AC701", confidence=2)
    assert discovery.preferred_candidate([ssh]) is None
    assert discovery.preferred_candidate([ssh, tuya]) == tuya
    assert discovery.preferred_candidate([tuya, known]) == known
    assert discovery.preferred_candidate([known, Candidate("192.168.1.5", "Other", confidence=2)]) is None


def test_scan_enriches_only_real_ssh_candidates(monkeypatch):
    monkeypatch.setitem(sys.modules, "tinytuya", SimpleNamespace(deviceScan=lambda **kwargs: {
        "192.168.1.1": {"gwId": "robot", "version": "3.3"},
        "192.168.1.2": {"gwId": "light-bulb"},
    }))

    class Stream:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def settimeout(self, value): pass
        def recv(self, count): return b"SSH-2.0-test\r\n"

    def connect(address, **kwargs):
        if address[0] == "192.168.1.1":
            return Stream()
        raise OSError("closed")

    monkeypatch.setattr(discovery.socket, "create_connection", connect)
    monkeypatch.setattr(discovery, "neighbor_macs", lambda: {"192.168.1.1": "AA:BB:CC:DD:EE:FF"})
    found = discovery.scan_network("192.168.1.0/30")
    assert len(found) == 1
    assert found[0].mac == "AA:BB:CC:DD:EE:FF"
    assert found[0].device_id == "robot"


def test_robot_port_hint_does_not_assume_model(monkeypatch):
    monkeypatch.setitem(sys.modules, "tinytuya", SimpleNamespace(deviceScan=lambda **kwargs: {}))
    class Stream:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def settimeout(self, value): pass
        def recv(self, count): return b"SSH-2.0-test\r\n"
    monkeypatch.setattr(discovery.socket, "create_connection", lambda *a, **k: Stream())
    monkeypatch.setattr(discovery, "neighbor_macs", lambda: {})
    found = discovery.scan_network("192.168.1.0/30")
    assert len(found) == 2
    assert all(c.confidence == 1 and not c.profile for c in found)
    assert discovery.preferred_candidate(found) is None


def test_windows_neighbor_cache_and_missing_arp(monkeypatch):
    monkeypatch.setattr(discovery.subprocess, "run", lambda *a, **k: SimpleNamespace(
        stdout="  192.168.1.50    aa-bb-cc-dd-ee-ff   dynamic\n"))
    assert discovery.neighbor_macs() == {"192.168.1.50": "AA:BB:CC:DD:EE:FF"}
    def missing(*args, **kwargs):
        raise FileNotFoundError()
    monkeypatch.setattr(discovery.subprocess, "run", missing)
    assert discovery.neighbor_macs() == {}
