"""Small, receive-only inventory of the three additional robot service ports."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import ipaddress
import re
import socket

from .models import VozLabError


@dataclass(frozen=True)
class ServiceInfo:
    port: int
    available: bool
    process: str
    detail: str


def inspect_services(remote):
    host = str(ipaddress.ip_address(remote.device.host))
    if not ipaddress.ip_address(host).is_private:
        raise VozLabError("Los servicios se consultan solo en una IP local.")
    owners = {}
    try:
        output = remote.run("netstat -lntp 2>/dev/null; true", limit=32768, timeout=5).decode("utf-8", errors="replace")
        for line in output.splitlines():
            match = re.search(r":(6668|8086|12345)\s+.*?\b\d+/([\w.-]+)\s*$", line)
            if match: owners[int(match[1])] = match[2][:60]
    except VozLabError:
        pass
    descriptions = {
        "node_display": "Datos de visualización. VozLab recibe batería, Wi-Fi y código de modo sin enviar comandos.",
        "node_tuya": "Servicio Tuya LAN. Sin lectura de estado integrada por este puerto.",
        "node_check2": "Diagnóstico de fábrica. Sin lectura de estado validada; no se envían órdenes de prueba.",
    }
    def probe(port):
        available, received = False, False
        try:
            with socket.create_connection((host, port), timeout=1) as stream:
                available = True
                stream.settimeout(.4)
                try: received = bool(stream.recv(32))
                except socket.timeout: pass
        except OSError:
            pass
        process = owners.get(port, "Sin identificar")
        detail = descriptions.get(process, "Servicio sin protocolo de estado reconocido.")
        if available: detail += " Envía datos al conectar." if received else " No envía datos iniciales."
        return ServiceInfo(port, available, process, detail)
    with ThreadPoolExecutor(max_workers=3) as pool:
        return list(pool.map(probe, (6668, 8086, 12345)))
