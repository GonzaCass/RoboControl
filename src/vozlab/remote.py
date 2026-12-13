from __future__ import annotations

import base64
from dataclasses import dataclass, field
import hashlib
import io
import re
from pathlib import Path
import shlex
import tarfile
import time
import uuid

import paramiko

from .models import Device, Snapshot, Sound, VozLabError, digest, inspect_wav, valid_filename, valid_remote_dir

MAX_LIBRARY = 64 * 1024 * 1024
MAX_REMOTE_FILE = 12 * 1024 * 1024
AUDIO_SUFFIXES = (".wav", ".mp3", ".ogg", ".flac")


def fingerprint(key) -> str:
    return "SHA256:" + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")


class TrustRequired(VozLabError):
    def __init__(self, host: str, key):
        self.host = host
        self.fingerprint = fingerprint(key)
        super().__init__(f"Primera conexión a {host}. Huella SSH: {self.fingerprint}")


@dataclass(frozen=True)
class ConnectionOptions:
    host: str
    username: str = "root"
    password: str = field(default="", repr=False)
    directory: str = "/usr/local/voice"
    profile: str = "gadnic-ac701"
    approved_fingerprint: str = ""
    legacy_ssh: bool = False
    port: int = 22


def read_audio_tar(data: bytes) -> dict[str, Sound]:
    if len(data) > MAX_LIBRARY:
        raise VozLabError("La biblioteca supera el límite de 64 MB de esta versión.")
    result = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:", encoding="utf-8") as archive:
            members = archive.getmembers()
            if len(members) > 3000 or sum(m.size for m in members) > MAX_LIBRARY:
                raise VozLabError("La carpeta contiene demasiados archivos o datos.")
            for entry in members:
                name = entry.name.removeprefix("./")
                if not entry.isfile() or "/" in name or not name.lower().endswith(AUDIO_SUFFIXES):
                    continue
                valid_filename(name)
                if entry.size > MAX_REMOTE_FILE:
                    raise VozLabError(f"Un audio supera los 12 MB: {name}")
                if name in result:
                    raise VozLabError("La biblioteca contiene nombres repetidos.")
                stream = archive.extractfile(entry)
                assert stream is not None
                result[name] = Sound(name, stream.read(), entry.mode & 0o777)
    except (tarfile.TarError, UnicodeError, EOFError) as exc:
        raise VozLabError("La aspiradora no entregó una biblioteca de audio legible.") from exc
    if not result:
        raise VozLabError("No hay audios en esa carpeta. En otros modelos, revisa la ruta de voces.")
    return result


class SSHRemote:
    def __init__(self, client, device: Device):
        self.client = client
        self.device = device

    @classmethod
    def connect(cls, options: ConnectionOptions, known_hosts: Path):
        import ipaddress
        try:
            address = ipaddress.ip_address(options.host)
            if address.version != 4 or not (address.is_private or address.is_link_local):
                raise ValueError()
        except ValueError as exc:
            raise VozLabError("Ingresa una dirección IPv4 de tu red local.") from exc
        directory = valid_remote_dir(options.directory)
        if not 1 <= options.port <= 65535:
            raise VozLabError("El puerto SSH no es válido.")
        if options.legacy_ssh or options.profile == "gadnic-z1300":
            from .legacy_remote import LegacySSHRemote
            return LegacySSHRemote.connect(options, known_hosts)
        client = paramiko.SSHClient()
        if known_hosts.exists():
            client.load_host_keys(str(known_hosts))

        class PinnedPolicy(paramiko.MissingHostKeyPolicy):
            def missing_host_key(self, ssh_client, host, key):
                if fingerprint(key) != options.approved_fingerprint:
                    raise TrustRequired(host, key)
                known_hosts.parent.mkdir(parents=True, exist_ok=True)
                ssh_client.get_host_keys().add(host, key.get_name(), key)
                ssh_client.save_host_keys(str(known_hosts))

        client.set_missing_host_key_policy(PinnedPolicy())
        try:
            client.connect(options.host, port=options.port, username=options.username, password=options.password,
                           look_for_keys=False, allow_agent=False, timeout=6,
                           auth_timeout=8, banner_timeout=6)
            transport = client.get_transport()
            assert transport is not None
            transport.set_keepalive(15)
            key = transport.get_remote_server_key()
            device = Device(options.host, fingerprint(key), directory, options.profile)
            remote = cls(client, device)
            remote.identify_hardware()
            return remote
        except TrustRequired:
            client.close()
            raise
        except paramiko.BadHostKeyException as exc:
            client.close()
            raise VozLabError("La huella SSH cambió. Comprueba la IP y el equipo; no se envió la contraseña. "
                              "Las claves confiables están en la carpeta de datos de VozLab.") from exc
        except paramiko.AuthenticationException as exc:
            client.close()
            raise VozLabError("SSH rechazó el acceso. Revisa usuario y contraseña. No se prueban listas de claves.") from exc
        except paramiko.ssh_exception.IncompatiblePeer as exc:
            client.close()
            raise VozLabError("El equipo usa algoritmos SSH no compatibles con el modo actual. "
                              "Para Z1300, elige Robot Serie Z1300. En otros modelos, activa Compatibilidad SSH antigua.") from exc
        except (paramiko.SSHException, OSError, TimeoutError) as exc:
            client.close()
            raise VozLabError("No se pudo conectar por SSH. Comprueba la IP, el puerto 22 y que estén en la misma red.") from exc

    def identify_hardware(self):
        # A MAC distinguishes robots which reuse a factory host key.
        try:
            addresses = self.run(
                'for i in wlan0 wlan1 eth0; do f="/sys/class/net/$i/address"; '
                'if [ -r "$f" ]; then cat "$f"; fi; done', limit=4096, timeout=5,
            ).decode("ascii", errors="ignore").splitlines()
            hardware = next((v.strip().lower() for v in addresses
                             if re.fullmatch(r"[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}", v.strip())
                             and v.strip() != "00:00:00:00:00:00"), "")
            if hardware:
                from dataclasses import replace
                self.device = replace(self.device, hardware_id=hardware)
        except (VozLabError, OSError):
            pass

    def _channel(self, command: str):
        transport = self.client.get_transport()
        if not transport or not transport.is_active():
            raise VozLabError("Se perdió la conexión SSH. Vuelve a conectar la aspiradora.")
        channel = transport.open_session(timeout=8)
        channel.settimeout(10)
        channel.exec_command(command)
        return channel

    def _collect(self, channel, *, limit=MAX_LIBRARY, timeout=45) -> bytes:
        output = bytearray()
        errors = bytearray()
        deadline = time.monotonic() + timeout
        try:
            while True:
                while channel.recv_ready():
                    output.extend(channel.recv(65536))
                    if len(output) > limit:
                        raise VozLabError("La respuesta de la aspiradora supera el tamaño admitido.")
                while channel.recv_stderr_ready():
                    errors.extend(channel.recv_stderr(4096))
                    if len(errors) > 32768:
                        raise VozLabError("La aspiradora devolvió una respuesta de error demasiado larga.")
                # Some embedded SSH servers send exit-status before the last
                # stdout packets. Wait for EOF, not just process exit.
                if (channel.eof_received or channel.closed) and channel.exit_status_ready() and not channel.recv_ready() and not channel.recv_stderr_ready():
                    break
                if time.monotonic() > deadline:
                    raise VozLabError("La aspiradora tardó demasiado en responder. Comprueba la conexión.")
                time.sleep(.01)
            code = channel.recv_exit_status()
            if code:
                detail = errors.decode("utf-8", errors="replace").strip()[:350]
                raise VozLabError(f"La aspiradora rechazó la operación (código {code}). " + detail)
            return bytes(output)
        finally:
            channel.close()

    def run(self, command: str, **kwargs) -> bytes:
        return self._collect(self._channel(command), **kwargs)

    def upload_bytes(self, command: str, data: bytes, timeout: float):
        channel = self._channel(command)
        try:
            channel.sendall(data)
            channel.shutdown_write()
            self._collect(channel, limit=32768, timeout=timeout)
        finally:
            channel.close()

    def read_library(self) -> Snapshot:
        path = shlex.quote(self.device.directory)
        data = self.run(f"tar -cf - -C {path} .")
        return Snapshot(self.device, read_audio_tar(data))

    def read_sound(self, name: str) -> bytes:
        valid_filename(name)
        path = shlex.quote(self.device.directory + "/" + name)
        return self.run("cat " + path, limit=MAX_REMOTE_FILE, timeout=15)

    def write_atomic(self, name: str, data: bytes, expected: str, mode: int) -> None:
        valid_filename(name)
        if len(data) > MAX_REMOTE_FILE:
            raise VozLabError("El audio es demasiado grande.")
        if digest(self.read_sound(name)) != expected:
            raise VozLabError("Ese audio cambió en la aspiradora. Actualiza la lista antes de reemplazarlo.")
        target = shlex.quote(self.device.directory + "/" + name)
        temporary_name = ".vozlab-" + uuid.uuid4().hex + ".tmp"
        temporary = shlex.quote(self.device.directory + "/" + temporary_name)
        try:
            self.upload_bytes("cat > " + temporary, data, 30)
            written = self.run("cat " + temporary, limit=MAX_REMOTE_FILE, timeout=15)
            if digest(written) != digest(data):
                raise VozLabError("La transferencia no pasó la verificación. El original no fue reemplazado.")
            # Check again immediately before the atomic rename.
            if digest(self.read_sound(name)) != expected:
                raise VozLabError("El archivo cambió durante la transferencia. No se reemplazó.")
            self.run(f"chmod {mode & 0o777:o} {temporary} && mv {temporary} {target}", limit=32768, timeout=15)
            if digest(self.read_sound(name)) != digest(data):
                raise VozLabError("No se pudo verificar el archivo instalado.")
        finally:
            try:
                self.run("rm -f " + temporary, limit=32768, timeout=5)
            except Exception:
                pass

    def play_audio(self, name: str, data: bytes | None = None) -> None:
        """Use only aplay. Never change mixers, move the robot or stop services."""
        valid_filename(name)
        preview = data is not None
        audio = data if preview else self.read_sound(name)
        assert audio is not None
        info = inspect_wav(audio, max_duration=30)
        if info.format.width != 2:
            raise VozLabError("La prueba en el robot admite WAV PCM de 16 bits, hasta 30 segundos.")
        temporary = "/tmp/vozlab-preview-" + uuid.uuid4().hex + ".wav"
        path = temporary if preview else self.device.directory + "/" + name
        quoted = shlex.quote(path)
        lock = "/tmp/vozlab-preview.lock"
        script = (
            "command -v aplay >/dev/null 2>&1 || { echo VOZLAB_NO_APLAY >&2; exit 70; }\n"
            f"mkdir {lock} 2>/dev/null || {{ echo VOZLAB_LOCKED >&2; exit 71; }}\n"
            f"trap 'rmdir {lock}' EXIT HUP INT TERM\n"
            'for f in /proc/asound/card*/pcm*p/sub*/status; do\n'
            '  if [ -r "$f" ]; then\n'
            '    case "$(cat "$f")" in *state:*) echo VOZLAB_AUDIO_BUSY >&2; exit 72;; esac\n'
            '  fi\n'
            'done\n'
            "aplay -q " + quoted
        )
        try:
            if preview:
                self.upload_bytes("cat > " + quoted, audio, 20)
                actual = self.run("cat " + quoted, limit=MAX_REMOTE_FILE, timeout=15)
                if digest(actual) != digest(audio):
                    raise VozLabError("El audio temporal de prueba no pasó la verificación.")
            self.run(script, limit=32768, timeout=info.duration + 15)
        except VozLabError as exc:
            text = str(exc)
            if "VOZLAB_NO_APLAY" in text:
                raise VozLabError("Este modelo no tiene aplay disponible. La prueba en el parlante no está soportada.") from exc
            if "VOZLAB_LOCKED" in text:
                raise VozLabError("Ya hay una prueba de sonido en curso. Espera a que termine. Si se interrumpió, reiniciar el robot limpia el bloqueo temporal.") from exc
            if "VOZLAB_AUDIO_BUSY" in text:
                raise VozLabError("La salida de audio del robot está ocupada. Espera a que termine su aviso y vuelve a probar.") from exc
            raise
        finally:
            if preview:
                try:
                    self.run("rm -f " + quoted, limit=32768, timeout=5)
                except Exception:
                    pass

    def close(self):
        self.client.close()
