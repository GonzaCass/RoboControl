from concurrent.futures import ThreadPoolExecutor, as_completed
import ipaddress
import socket
import re
import subprocess
import sys
from dataclasses import replace

import psutil

from .models import Candidate, VozLabError


def neighbor_macs() -> dict[str, str]:
    """Read the OS neighbor cache after TCP probes; never resolve external names."""
    try:
        options = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        result = subprocess.run(["arp", "-a"], capture_output=True, text=True,
                                errors="replace", timeout=3, **options)
        pairs = re.findall(r"(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9a-fA-F]{2}(?:[:-][0-9a-fA-F]{2}){5})", result.stdout)
        return {host: mac.replace("-", ":").upper() for host, mac in pairs}
    except (OSError, subprocess.SubprocessError):
        return {}


def describe_candidate(host, info, banner):
    # This shared product identifier was observed on the supported AC701.
    # It is a useful hint, not proof of model/firmware compatibility.
    product = str(info.get("productKey", ""))
    known = product == "jzaunxap54o7v8hc"
    note = ("Posible Robot Serie AC701 · producto Tuya reconocido" if known else
            "Tuya + SSH · posible aspiradora" if info else
            "Equipo con SSH · modelo sin identificar")
    return Candidate(host, note, mac=str(info.get("mac", "")),
                     device_id=str(info.get("gwId") or info.get("id") or ""),
                     product_key=product, protocol=str(info.get("version", "")),
                     banner=banner.decode("ascii", errors="replace").splitlines()[0][:160],
                     name=str(info.get("name", ""))[:100], confidence=2 if known else 1 if info else 0,
                     profile="gadnic-ac701" if known else "")


def preferred_candidate(candidates):
    probable = [candidate for candidate in candidates if candidate.confidence > 0]
    if not probable:
        return None
    best = max(candidate.confidence for candidate in probable)
    matches = [candidate for candidate in probable if candidate.confidence == best]
    return matches[0] if len(matches) == 1 else None


def scan_networks(networks, progress=lambda text: None):
    found = {}
    for network in dict.fromkeys(networks):
        for candidate in scan_network(network, progress):
            found[candidate.host] = candidate
    return sorted(found.values(), key=lambda c: (-c.confidence, int(ipaddress.ip_address(c.host))))


def has_robot_ports(host):
    # Some firmware stops sending UDP announcements. Check only the three
    # additional service ports observed on the AC701, without authentication.
    for port in (6668, 8086, 12345):
        try:
            with socket.create_connection((host, port), timeout=.3):
                pass
        except OSError:
            return False
    return True


def local_networks() -> list[tuple[str, str]]:
    result = []
    seen = set()
    for name, entries in psutil.net_if_addrs().items():
        for entry in entries:
            if entry.family != socket.AF_INET:
                continue
            address = ipaddress.ip_address(entry.address)
            if address.is_loopback or not address.is_private:
                continue
            network = str(ipaddress.ip_network(entry.address + "/24", strict=False))
            if network not in seen:
                seen.add(network)
                result.append((name, network))
    return result


def scan_network(cidr: str, progress=lambda text: None) -> list[Candidate]:
    try:
        network = ipaddress.ip_network(cidr, strict=False)
        if network.version != 4 or network.num_addresses > 256 or not network.is_private:
            raise ValueError()
    except ValueError as exc:
        raise VozLabError("Usa una red IPv4 local de hasta 256 direcciones, por ejemplo 192.168.1.0/24.") from exc
    progress("Escuchando anuncios Tuya…")
    tuya = {}
    try:
        import tinytuya
        found = tinytuya.deviceScan(verbose=False, maxretry=6, poll=False, forcescan=False)
        tuya = {ip: info for ip, info in found.items() if ipaddress.ip_address(ip) in network}
    except (OSError, ValueError):
        pass  # TCP discovery still works when UDP is blocked by the firewall.
    progress("Buscando equipos con SSH en " + str(network) + "…")

    def check(address):
        host = str(address)
        try:
            with socket.create_connection((host, 22), timeout=.35) as stream:
                stream.settimeout(.35)
                banner = stream.recv(160)
                if not banner.startswith(b"SSH-"):
                    return None
                candidate = describe_candidate(host, tuya.get(host, {}), banner)
                if not candidate.confidence and has_robot_ports(host):
                    candidate = replace(candidate, confidence=1,
                                        note="Posible aspiradora · puertos compatibles con AC701 (22, 6668, 8086, 12345)")
                return candidate
        except (OSError, TimeoutError):
            return None

    result = []
    with ThreadPoolExecutor(max_workers=28) as pool:
        futures = [pool.submit(check, address) for address in network.hosts()]
        for future in as_completed(futures):
            candidate = future.result()
            if candidate:
                result.append(candidate)
    macs = neighbor_macs()
    result = [replace(c, mac=c.mac or macs.get(c.host, "")) for c in result]
    return sorted(result, key=lambda c: (-c.confidence, int(ipaddress.ip_address(c.host))))
