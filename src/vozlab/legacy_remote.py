"""Scoped compatibility for SSH-RSA/SHA1 peers; modern profiles keep Paramiko."""
import asyncio
import base64
from concurrent.futures import TimeoutError as FutureTimeout
from pathlib import Path
import threading
import shlex

import asyncssh
import paramiko

from .models import Device, VozLabError, valid_remote_dir
from .remote import ConnectionOptions, MAX_LIBRARY, SSHRemote, TrustRequired, fingerprint, read_audio_tar
from .models import Snapshot


class _PublicKey:
    def __init__(self, key):
        fields = key.export_public_key("openssh").split()
        self.name = fields[0].decode("ascii")
        self.data = base64.b64decode(fields[1])

    def asbytes(self): return self.data
    def get_name(self): return self.name
    def get_base64(self): return base64.b64encode(self.data).decode("ascii")


class _PinnedClient(asyncssh.SSHClient):
    def __init__(self, options, path):
        self.options = options
        self.path = path
        self.failure = None
        self.key = None

    def validate_host_public_key(self, host, addr, port, key):
        self.key = _PublicKey(key)
        token = host if port == 22 else f"[{host}]:{port}"
        try:
            known = paramiko.HostKeys()
            if self.path.exists(): known.load(str(self.path))
            existing = known.lookup(token)
            if existing:
                if any(k.asbytes() == self.key.asbytes() for k in existing.values()):
                    return True
                raise VozLabError("La huella SSH cambió. Comprueba la IP y el equipo; no se envió la contraseña.")
            if fingerprint(self.key) != self.options.approved_fingerprint:
                raise TrustRequired(token, self.key)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            known.add(token, self.key.get_name(), self.key)
            known.save(str(self.path))
            return True
        except (VozLabError, OSError, ValueError, paramiko.SSHException) as exc:
            self.failure = exc
            return False


class _SSHLoop:
    def __init__(self):
        self.loop = asyncio.new_event_loop()
        self.connection = None
        self.closed = False
        self.thread = threading.Thread(target=self._run, name="vozlab-legacy-ssh", daemon=True)
        self.thread.start()

    def _run(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()
        self.loop.close()

    def call(self, coroutine, timeout):
        future = asyncio.run_coroutine_threadsafe(coroutine, self.loop)
        try:
            return future.result(timeout)
        except FutureTimeout as exc:
            future.cancel()
            raise VozLabError("La aspiradora tardó demasiado en responder. Comprueba la conexión.") from exc

    async def connect(self, options, policy):
        self.connection = await asyncssh.connect(
            options.host, port=options.port, username=options.username, password=options.password,
            client_factory=lambda: policy, known_hosts=([], [], []), config=None,
            client_keys=[], agent_path=None, public_key_auth=False, kbdint_auth=False,
            preferred_auth="password", connect_timeout=6, login_timeout=8,
            keepalive_interval=15, keepalive_count_max=3,
            server_host_key_algs="+ssh-rsa",
            kex_algs="+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1,diffie-hellman-group-exchange-sha1",
            encryption_algs="+aes128-cbc,aes192-cbc,aes256-cbc",
            mac_algs="+hmac-sha1",
        )

    async def command(self, command, data, limit, timeout):
        process = await self.connection.create_process(command, encoding=None)
        async def read(reader, maximum):
            output = bytearray()
            while True:
                part = await reader.read(65536)
                if not part: return bytes(output)
                output.extend(part)
                if len(output) > maximum:
                    raise VozLabError("La respuesta de la aspiradora supera el tamaño permitido.")
        async def collect():
            if data is not None:
                process.stdin.write(data)
                await process.stdin.drain()
            process.stdin.write_eof()
            output, errors = await asyncio.gather(read(process.stdout, limit), read(process.stderr, 32768))
            await process.wait_closed()
            if process.exit_status != 0:
                detail = errors.decode("utf-8", errors="replace").strip()[:350]
                raise VozLabError(f"La aspiradora rechazó la operación (código {process.exit_status}). " + detail)
            return output
        try:
            return await asyncio.wait_for(collect(), timeout)
        except asyncio.TimeoutError as exc:
            raise VozLabError("La aspiradora tardó demasiado en responder. Comprueba la conexión.") from exc
        finally:
            process.close()
            await process.wait_closed()

    async def _disconnect(self):
        if self.connection:
            self.connection.close()
            await self.connection.wait_closed()
        pending = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
        for task in pending: task.cancel()
        if pending: await asyncio.gather(*pending, return_exceptions=True)

    def close(self):
        if self.closed: return
        self.closed = True
        try:
            self.call(self._disconnect(), 5)
        finally:
            self.loop.call_soon_threadsafe(self.loop.stop)
            self.thread.join(6)


class LegacySSHRemote(SSHRemote):
    @classmethod
    def connect(cls, options: ConnectionOptions, known_hosts: Path):
        engine = _SSHLoop()
        policy = _PinnedClient(options, known_hosts)
        try:
            engine.call(engine.connect(options, policy), 16)
            assert policy.key is not None
            remote = cls(None, Device(options.host, fingerprint(policy.key), valid_remote_dir(options.directory), options.profile))
            remote.engine = engine
            remote.identify_hardware()
            return remote
        except Exception as exc:
            engine.close()
            if policy.failure:
                raise policy.failure from exc
            if isinstance(exc, asyncssh.PermissionDenied):
                raise VozLabError("SSH rechazó el acceso. Revisa usuario y contraseña.") from exc
            if isinstance(exc, VozLabError): raise
            raise VozLabError("No se pudo conectar con SSH compatible. Revisa la IP, el puerto y las credenciales.") from exc

    def run(self, command, *, limit=MAX_LIBRARY, timeout=45):
        try:
            return self.engine.call(self.engine.command(command, None, limit, timeout), timeout + 3)
        except (asyncssh.Error, OSError) as exc:
            raise VozLabError("Se interrumpió la conexión SSH con la aspiradora.") from exc

    def read_library(self):
        # /usr/default may also contain configuration. Transfer only flat audio
        # files, without following links or archiving the rest of that folder.
        command = (
            "cd " + shlex.quote(self.device.directory) + " || exit 1\n"
            "set --\n"
            'for f in ./*; do\n'
            '  [ -f "$f" ] && [ ! -L "$f" ] || continue\n'
            '  case "$f" in\n'
            '    *.[wW][aA][vV]|*.[mM][pP]3|*.[oO][gG][gG]|*.[fF][lL][aA][cC]) set -- "$@" "$f";;\n'
            '  esac\n'
            'done\n'
            '[ "$#" -gt 0 ] || { echo "No audio files" >&2; exit 1; }\n'
            'tar -cf - "$@"'
        )
        return Snapshot(self.device, read_audio_tar(self.run(command)))

    def upload_bytes(self, command, data, timeout):
        try:
            self.engine.call(self.engine.command(command, data, 32768, timeout), timeout + 3)
        except (asyncssh.Error, OSError) as exc:
            raise VozLabError("Se interrumpió la transferencia SSH.") from exc

    def close(self):
        self.engine.close()
