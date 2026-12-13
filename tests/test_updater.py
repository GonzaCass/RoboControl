import hashlib
import zipfile

import pytest

from vozlab.updater import (
    UpdateInfo,
    is_newer_version,
    launch_windows_updater,
    parse_release_payload,
    parse_sha256sums,
    parse_version,
    verify_sha256,
)


def test_version_parsing_and_comparison():
    assert parse_version("v0.4.0") == (0, 4, 0)
    assert parse_version("1.2") == (1, 2)
    assert is_newer_version("v0.4.1", "0.4.0")
    assert is_newer_version("1.0.0", "0.9.9")
    assert not is_newer_version("v0.4.0", "0.4.0")
    assert not is_newer_version("v0.3.0", "0.4.0")


def test_parse_release_payload_extracts_windows_zip_and_checksums():
    payload = {
        "tag_name": "v0.5.0",
        "html_url": "https://github.com/GonzaCass/RoboControl/releases/tag/v0.5.0",
        "body": "Mejoras de estabilidad.",
        "assets": [
            {
                "name": "RoboControl-0.5.0-Windows-x64.zip",
                "browser_download_url": "https://github.com/GonzaCass/RoboControl/releases/download/v0.5.0/RoboControl-0.5.0-Windows-x64.zip",
                "size": 104857600,
            },
            {
                "name": "SHA256SUMS.txt",
                "browser_download_url": "https://github.com/GonzaCass/RoboControl/releases/download/v0.5.0/SHA256SUMS.txt",
                "size": 190,
            },
        ],
    }
    info = parse_release_payload(payload, current_version="0.4.0")
    assert isinstance(info, UpdateInfo)
    assert info.is_newer
    assert info.latest_version == "0.5.0"
    assert info.asset_name == "RoboControl-0.5.0-Windows-x64.zip"
    assert info.checksums_url.endswith("SHA256SUMS.txt")


def test_sha256_parsing_and_verification(tmp_path):
    sample = tmp_path / "RoboControl-0.5.0-Windows-x64.zip"
    sample.write_bytes(b"robocontrol-test-payload")
    digest = hashlib.sha256(sample.read_bytes()).hexdigest()
    sums = parse_sha256sums(f"{digest}  RoboControl-0.5.0-Windows-x64.zip\n")
    assert sums["RoboControl-0.5.0-Windows-x64.zip"] == digest
    verify_sha256(sample, digest)
    with pytest.raises(ValueError, match="SHA-256"):
        verify_sha256(sample, "0" * 64)


def test_windows_updater_script_preserves_voicepacks(tmp_path):
    source = tmp_path / "stage" / "RoboControl"
    source.mkdir(parents=True)
    target = tmp_path / "installed"
    target.mkdir()
    script = launch_windows_updater(source, target_dir=target)
    text = script.read_text(encoding="utf-8")
    assert '/XD "voicepacks"' in text
    assert "RoboControl.exe" in text
