"""Automatic update checker and safe self-updater for RoboControl via GitHub Releases."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

APP_VERSION = "0.4.0"
GITHUB_REPO = "GonzaCass/RoboControl"
LATEST_RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE_URL = f"https://github.com/{GITHUB_REPO}/releases"
USER_AGENT = f"RoboControl/{APP_VERSION}"


@dataclass(frozen=True)
class UpdateInfo:
    current_version: str
    latest_version: str
    release_url: str
    notes: str = ""
    asset_name: str = ""
    asset_url: str = ""
    asset_size: int = 0
    checksums_url: str = ""

    @property
    def is_newer(self) -> bool:
        return is_newer_version(self.latest_version, self.current_version)


def parse_version(tag: str) -> tuple[int, ...]:
    """Parse semantic version tags like 'v0.4.0' or '0.4.1' into comparable integer tuples."""
    cleaned = tag.strip().lstrip("vV")
    nums = [int(part) for part in re.findall(r"\d+", cleaned.split("-", 1)[0])]
    return tuple(nums) if nums else (0,)


def is_newer_version(latest: str, current: str = APP_VERSION) -> bool:
    a, b = parse_version(latest), parse_version(current)
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


def parse_release_payload(data: dict, *, current_version: str = APP_VERSION) -> UpdateInfo:
    tag = str(data.get("tag_name") or "").strip()
    if not tag:
        raise ValueError("La respuesta de GitHub no contiene tag_name.")
    release_url = str(data.get("html_url") or RELEASES_PAGE_URL).strip()
    notes = str(data.get("body") or "").strip()
    asset_name = ""
    asset_url = ""
    asset_size = 0
    checksums_url = ""
    for asset in data.get("assets") or []:
        name = str(asset.get("name") or "")
        url = str(asset.get("browser_download_url") or "")
        if not url.startswith("https://"):
            continue
        if name.lower().endswith("-windows-x64.zip") and not asset_url:
            asset_name = name
            asset_url = url
            asset_size = int(asset.get("size") or 0)
        elif name.upper() == "SHA256SUMS.TXT":
            checksums_url = url
    return UpdateInfo(
        current_version=current_version,
        latest_version=tag.lstrip("vV"),
        release_url=release_url,
        notes=notes,
        asset_name=asset_name,
        asset_url=asset_url,
        asset_size=asset_size,
        checksums_url=checksums_url,
    )


def check_for_updates(
    *,
    current_version: str = APP_VERSION,
    api_url: str = LATEST_RELEASE_API,
    timeout: float = 6.0,
) -> UpdateInfo:
    """Query GitHub Releases API for the latest stable version."""
    req = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return parse_release_payload(payload, current_version=current_version)


def parse_sha256sums(text: str) -> dict[str, str]:
    """Parse standard 'sha256  filename' checksum lines."""
    result: dict[str, str] = {}
    for line in text.splitlines():
        match = re.match(r"^\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$", line)
        if match:
            result[match.group(2).strip()] = match.group(1).lower()
    return result


def verify_sha256(path: Path, expected_hex: str) -> None:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            hasher.update(chunk)
    actual = hasher.hexdigest().lower()
    if actual != expected_hex.lower():
        raise ValueError("La verificación SHA-256 del paquete de actualización falló.")


def download_and_stage_update(
    info: UpdateInfo,
    *,
    progress=lambda text: None,
    timeout: float = 60.0,
) -> Path:
    """Download the Windows release ZIP, verify SHA-256 if published, and extract it to a temp folder."""
    if not info.asset_url.startswith("https://"):
        raise ValueError("Esta publicación no incluye un paquete descargable de Windows.")
    stage_dir = Path(tempfile.mkdtemp(prefix="robocontrol-update-"))
    zip_path = stage_dir / (info.asset_name or "RoboControl-update.zip")

    progress(f"Descargando RoboControl v{info.latest_version}…")
    req = urllib.request.Request(info.asset_url, headers={"User-Agent": USER_AGENT})
    downloaded = 0
    with urllib.request.urlopen(req, timeout=timeout) as resp, zip_path.open("wb") as out:
        total = int(resp.headers.get("Content-Length") or info.asset_size or 0)
        while chunk := resp.read(65536):
            out.write(chunk)
            downloaded += len(chunk)
            if total > 0:
                pct = min(100, int(downloaded * 100 / total))
                progress(f"Descargando v{info.latest_version}… {pct}%")

    if info.checksums_url.startswith("https://"):
        progress("Verificando integridad SHA-256…")
        chk_req = urllib.request.Request(info.checksums_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(chk_req, timeout=15.0) as resp:
            sums = parse_sha256sums(resp.read().decode("utf-8", errors="replace"))
        expected = sums.get(info.asset_name)
        if expected:
            verify_sha256(zip_path, expected)

    progress("Extrayendo actualización…")
    extract_dir = stage_dir / "extracted"
    extract_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        for member in archive.infolist():
            target = (extract_dir / member.filename).resolve()
            if not str(target).startswith(str(extract_dir.resolve())):
                raise ValueError("El archivo ZIP contiene una ruta no válida.")
        archive.extractall(extract_dir)

    source_root = extract_dir / "RoboControl"
    if not (source_root / "RoboControl.exe").is_file():
        candidates = list(extract_dir.rglob("RoboControl.exe"))
        if not candidates:
            raise ValueError("El paquete descargado no contiene RoboControl.exe.")
        source_root = candidates[0].parent
    return source_root


def can_self_update() -> bool:
    """Return True when running as the packaged Windows RoboControl.exe."""
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def launch_windows_updater(source_dir: Path, target_dir: Path | None = None) -> Path:
    """Spawn a detached Windows batch helper that swaps the app folder (preserving voicepacks/) and relaunches."""
    if not can_self_update() and target_dir is None:
        raise RuntimeError("La instalación automática solo está disponible en el ejecutable compilado de Windows.")
    install_dir = (target_dir or Path(sys.executable).resolve().parent).resolve()
    exe_path = install_dir / "RoboControl.exe"
    pid = os.getpid()
    script_path = source_dir.parent / "apply_update.cmd"
    # Use robocopy /MIR excluding voicepacks so user voice packs are always preserved
    script = (
        "@echo off\r\n"
        "setlocal\r\n"
        f":waitloop\r\n"
        f"tasklist /FI \"PID eq {pid}\" 2>NUL | find \"{pid}\" >NUL\r\n"
        "if not errorlevel 1 (\r\n"
        "  timeout /t 1 /nobreak >NUL\r\n"
        "  goto waitloop\r\n"
        ")\r\n"
        f'robocopy "{source_dir}" "{install_dir}" /MIR /XD "voicepacks" /R:3 /W:1 >NUL\r\n'
        f'start "" "{exe_path}"\r\n'
        f'rmdir /S /Q "{source_dir.parent}" >NUL 2>&1\r\n'
    )
    script_path.write_text(script, encoding="utf-8")
    if target_dir is None:
        creationflags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(["cmd.exe", "/c", str(script_path)], creationflags=creationflags, close_fds=True)
    return script_path
