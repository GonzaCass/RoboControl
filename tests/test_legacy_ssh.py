import asyncio
from dataclasses import replace
import io
import shlex
import tarfile

import asyncssh
import pytest

from vozlab.demo import tone
from vozlab.legacy_remote import _SSHLoop
from vozlab.models import VozLabError, digest
from vozlab.remote import ConnectionOptions, SSHRemote, TrustRequired


class OldRobot(asyncssh.SSHServer):
    def __init__(self, state): self.state = state
    def begin_auth(self, username): return True
    def password_auth_supported(self): return True
    def validate_password(self, username, password):
        self.state["auth"] += 1
        return username == "root" and password == "Bv2018"


@pytest.fixture(params=["diffie-hellman-group14-sha256", "diffie-hellman-group14-sha1"])
def old_robot(request):
    runner = _SSHLoop()
    state = {"auth": 0, "files": {"/usr/default/充电中.wav": tone(1)}}
    async def process(proc):
        command = proc.command
        if command.startswith("for i in wlan0"):
            output = b"aa:bb:cc:dd:ee:01\n"
        elif 'tar -cf - ' in command:
            stream = io.BytesIO()
            with tarfile.open(fileobj=stream, mode="w") as archive:
                data = state["files"]["/usr/default/充电中.wav"]
                info = tarfile.TarInfo("./充电中.wav"); info.size = len(data); info.mode = 0o644
                archive.addfile(info, io.BytesIO(data))
                extra = tarfile.TarInfo("./system.cfg"); extra.size = 3
                archive.addfile(extra, io.BytesIO(b"cfg"))
            output = stream.getvalue()
        elif command.startswith("cat > "):
            state["files"][shlex.split(command)[2]] = await proc.stdin.read()
            output = b""
        elif command.startswith("cat "):
            output = state["files"][shlex.split(command)[1]]
        elif command.startswith("chmod "):
            args = shlex.split(command)
            state["files"][args[-1]] = state["files"].pop(args[2])
            output = b""
        elif command.startswith("rm -f "):
            state["files"].pop(shlex.split(command)[2], None); output = b""
        elif command == "large": output = b"x" * 200000
        elif command == "slow":
            await asyncio.sleep(2); output = b"late"
        else:
            proc.stderr.write(b"unknown fixture command"); proc.exit(1); return
        proc.stdout.write(output); proc.exit(0)
    async def start():
        keypair = asyncssh.load_keypairs([asyncssh.generate_private_key("ssh-rsa", key_size=2048)])[0]
        keypair.host_key_algorithms = (b"ssh-rsa",)
        return await asyncssh.create_server(lambda: OldRobot(state), "127.0.0.1", 0,
            server_host_keys=[keypair],
            signature_algs=["ssh-rsa"], kex_algs=[request.param],
            encryption_algs=["aes128-cbc"], mac_algs=["hmac-sha1"],
            process_factory=process, encoding=None)
    listener = runner.call(start(), 10)
    state["port"] = listener.get_port()
    try:
        yield state
    finally:
        async def stop(): listener.close(); await listener.wait_closed()
        runner.call(stop(), 5); runner.close()


def options(robot):
    return ConnectionOptions("127.0.0.1", password="Bv2018", directory="/usr/default",
                             profile="gadnic-z1300", port=robot["port"])


def test_legacy_peer_pin_before_password_read_and_atomic_replace(old_robot, tmp_path):
    config = options(old_robot); hosts = tmp_path / "known_hosts"
    with pytest.raises(TrustRequired) as first:
        SSHRemote.connect(config, hosts)
    assert old_robot["auth"] == 0
    assert not hosts.exists()
    config = replace(config, approved_fingerprint=first.value.fingerprint)
    remote = SSHRemote.connect(config, hosts)
    try:
        assert remote.device.title == "Robot Serie Z1300 (Smart Nav)"
        assert remote.device.directory == "/usr/default"
        assert remote.device.hardware_id == "aa:bb:cc:dd:ee:01"
        snapshot = remote.read_library()
        assert set(snapshot.sounds) == {"充电中.wav"}  # no firmware/config files
        before = remote.read_sound("充电中.wav")
        replacement = tone(5)
        remote.write_atomic("充电中.wav", replacement, digest(before), 0o644)
        assert remote.read_sound("充电中.wav") == replacement
        assert not any(".vozlab-" in path for path in old_robot["files"])
        with pytest.raises(VozLabError, match="tamaño"):
            remote.run("large", limit=1000)
        with pytest.raises(VozLabError, match="demasiado"):
            remote.run("slow", timeout=.1)
    finally:
        remote.close()
    # Trust persists across reconnects even without another approval.
    remote = SSHRemote.connect(options(old_robot), hosts); remote.close()
    old_robot["auth"] = 0
    wrong = asyncssh.generate_private_key("ssh-rsa", key_size=2048).export_public_key().decode().strip()
    hosts.write_text(f"[127.0.0.1]:{old_robot['port']} {wrong}\n", encoding="utf-8")
    with pytest.raises(VozLabError, match="huella SSH cambió"):
        SSHRemote.connect(options(old_robot), hosts)
    assert old_robot["auth"] == 0


def test_modern_mode_is_not_globally_downgraded(old_robot, tmp_path):
    config = replace(options(old_robot), profile="gadnic-ac701")
    with pytest.raises(VozLabError, match="algoritmos SSH"):
        SSHRemote.connect(config, tmp_path / "known_hosts")
    assert old_robot["auth"] == 0


def test_legacy_auth_failure_is_reported_separately(old_robot, tmp_path):
    config = options(old_robot); hosts = tmp_path / "known_hosts"
    with pytest.raises(TrustRequired) as first:
        SSHRemote.connect(config, hosts)
    with pytest.raises(VozLabError, match="rechazó el acceso"):
        SSHRemote.connect(replace(config, approved_fingerprint=first.value.fingerprint, password="wrong"), hosts)
    assert old_robot["auth"] >= 1
