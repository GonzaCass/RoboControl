# RoboControl

<p align="center">
  <strong>🇬🇧 English</strong> &nbsp;·&nbsp; <a href="README.es.md">🇪🇸 Español</a>
</p>

**Local desktop control, live LiDAR map, maintenance, and custom voice packs for robot vacuums — 100% private, zero cloud required.**

Discover your robot vacuum on your local Wi-Fi network, view its live 2D LiDAR map, start cleaning or drive it manually with the on-screen D-Pad or `W A S D` keys, track consumable wear, and customize spoken voice prompts with automatic immutable backups.

Version **0.4.0** adds automatic update checking and one-click SHA-256 verified self-updating via GitHub Releases, on top of the minimalist Graphite Dark / Pearl Light interface, simplified 4-section icon navigation, compact single-row status header, and 3-tab control panel (*Cleaning · Base · Manual*). See [local services & control validation details](docs/LOCAL_SERVICES.md).

Independent community project; not affiliated with any vacuum manufacturer or Tuya. Prebuilt for Windows 10/11 (64-bit) as `RoboControl.exe`. Also runs from Python on Linux and macOS.

---

## Screenshots

### Live LiDAR Map & Control Panel (Dark / Light Themes)
![Live Map and Cleaning — Dark Theme](docs/screenshots/map-control.png)

![Live Map and Cleaning — Light Theme](docs/screenshots/map-control-light.png)

### Maintenance, Voice Studio & Connection
| Maintenance & Automations | Voice & Audio Library |
| --- | --- |
| ![Maintenance & consumables](docs/screenshots/maintenance.png) | ![Voice library](docs/screenshots/library.png) |

![Connection screen](docs/screenshots/connect.png)

---

## Key Features

- **Automatic LAN discovery**: scans local `/24` networks, reads MAC, Tuya announcements, and SSH banners, and verifies the SSH host fingerprint before sending any credentials.
- **Live 2D LiDAR map & navigation**: displays rooms, cleaning trajectory, carpets, dock beacon, and click-to-go target navigation (on supported AC701 firmware over TCP `8086`).
- **Direct manual driving (`W A S D` + Space)**: control the robot directly with the on-screen D-Pad or keyboard shortcuts.
- **Consumables & station maintenance**: inspect wear percentages for brushes, HEPA filter, mop pads, dust bag, and cleaning solution, plus robot automation toggles.
- **Custom voice studio & VoicePacks**:
  - Preview current robot audio, original backup audio, or replacement files directly on your PC or over the robot's speaker (`aplay`).
  - Automatic conversion from WAV, MP3, OGG, FLAC, or M4A to the exact 16-bit PCM WAV format required by each target, with optional volume boost (`+3` to `+12 dB` with peak limiting).
  - Immutable first-time SHA-256 verified backup before any write, per-sound or full restoration, and ZIP export.
  - Import and create portable `*.vozlab.zip` VoicePacks (drop them into the `voicepacks/` folder next to `RoboControl.exe`).
- **Generic & extensible**: preconfigured profiles for AC701-series and Z1300-series robots (including legacy `ssh-rsa` compatibility), plus an experimental mode for any SSH-accessible robot vacuum.

No copyrighted recordings, character voices, or AI models are distributed. Demo mode synthesizes pure test tones and a simulated LiDAR map.

---

## Quick Start (Windows)

1. Download **`RoboControl-0.3.0-Windows-x64.zip`** from [Releases](https://github.com/GonzaCass/RoboControl/releases).
2. Extract the full folder (keep `_internal` next to `RoboControl.exe`) and launch **`RoboControl.exe`**. No Python installation required.
3. Click **Buscar en mi red** (or enter your robot's local IP) and connect over SSH, confirming the fingerprint on first connection.
4. Use **Mapa y Limpieza** to control the robot, or **Voces y Audio** to back up and customize voices.

---

## Running from Source

Requires Python 3.11 or newer:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe run.py

# Demo mode (simulated tones and LiDAR map, no robot required):
.\.venv\Scripts\python.exe run.py --demo

# Run automated test suite:
.\.venv\Scripts\python.exe -m pytest -q
```

On Linux/macOS, use `python3` and `.venv/bin/python`.

## Building the Windows Executable

```powershell
.\.venv\Scripts\python.exe tools/build_release.py
.\.venv\Scripts\python.exe tools/package_release.py
```

The standalone bundle is created in `dist/RoboControl/RoboControl.exe`.

## Documentation & License

- [Versión en Español (README.es.md)](README.es.md)
- [Architecture](docs/ARCHITECTURE.md) · [Local Services & Protocol](docs/LOCAL_SERVICES.md) · [VoicePack Format](docs/PACK_FORMAT.md)
- [Security Policy](SECURITY.md) · [Third-Party Notices](THIRD_PARTY.md) · [MIT License](LICENSE)
