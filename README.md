# Ayoub Flash Tool — Android Service & Diagnostic Utility (AK Digital • Phase 9 Pro)

An educational, open-source Windows desktop utility built with **Python 3.10+** and **PyWebView** for inspecting Android device diagnostics, verifying official firmware integrity, backing up your own partitions, and restoring official manufacturer stock firmware on devices you own.

## Scope & Legal Disclaimer

> **This tool is for servicing devices you OWN. You confirm legal ownership. Flashing firmware can brick your device if wrong files are used. The author assumes no liability for damage or misuse.**

- **In scope**: Read-only diagnostics (`adb`, `fastboot`, `heimdall detect/print-pit`, `mtkclient printgpt`, `edl printgpt/getstorageinfo`, `spd_dump --print-chip-info/--print-gpt`), offline firmware checksum & ZIP inspection, personal partition & PIT/APK backups, official stock firmware restoration, Wireless ADB (TCP/IP & Android 11+ pairing), and submitting an existing official Huawei OEM unlock code.
- **Strictly out of scope**: Factory Reset Protection (FRP) bypass, vulnerability/CVE exploitation, and unauthorized bootloader unlocking.
- Acceptance of the Terms of Use is stored locally in `%APPDATA%/AyoubServiceTool/legal_accepted.txt` and enforced before any write or backup operation alongside single-use operation approval tokens.

## What's New in Phase 9 Pro

- **Frozen Windows EXE Persistence & Compatibility**: Fixed PyInstaller one-file storage so `captures/` and `backups/` persist next to `Ayoub_Service_Tool.exe` instead of temporary `_MEIPASS`, and fixed `mtkclient` / `edl` CLI resolution in frozen builds.
- **Zero-Inline Strict CSP + Bilingual AR/EN UI**: Removed all inline `style=""` attributes for 100% strict `style-src 'self'` compliance on Windows Edge WebView2, added an offline **Arabic (RTL) / English (LTR)** switcher, and added live console level filters & search.
- **Expanded Open-Source Operations**:
  - **ADB & Fastboot**: `fastbootd` userspace reboot, temporary RAM boot (`fastboot boot`), filtered package listing (`-3`, `-s`, `-d`, all), serialized screenshot capture, and full redacted Device Health Report export.
  - **Samsung (Heimdall)**: `heimdall detect` verification and `download-pit` safety PIT backup.
  - **MediaTek (`mtkclient`)**: Preloader safety backup and `reset` safe exit from BROM/Preloader.
  - **Qualcomm (`edl`)**: UFS/eMMC `getstorageinfo` telemetry and `reset` safe exit from EDL 9008.
  - **Unisoc / SPD (`spd_dump`)**: Single-partition backup alongside full backup.
  - **Offline Integrity & Wireless ADB**: Local SHA-256 / SHA-1 / MD5 calculator, read-only OTA/firmware `.zip` archive inspector, Android 11+ `adb pair` (with redacted 6-digit pairing codes) & `adb disconnect`, expanded Arabic BCP-47 locales, and quick output folder buttons.

## Installation

### 1. Python Environment (Windows 10/11)
```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. External Open-Source Binaries
Place the official binaries inside `tools/` (next to `main.py` or `Ayoub_Service_Tool.exe`) or add them to your Windows `PATH`:
- **Google Android SDK Platform-Tools** (`adb.exe`, `fastboot.exe`): `winget install -e --id Google.PlatformTools` or download into `tools/platform-tools/`.
- **Heimdall** (`heimdall.exe`): place in `tools/heimdall/`.
- **spd_dump** (`spd_dump.exe`): place in `tools/spd_dump/`.
- **scrcpy** (`scrcpy.exe` + `scrcpy-server`): place in `tools/scrcpy/`.
- **payload-dumper-go** (`payload-dumper-go.exe`): place in `tools/payload-dumper-go/`.
- **mtkclient** (optional): `pip install git+https://github.com/bkerler/mtkclient.git` (or standalone CLI in `tools/mtkclient/`).
- **edl** (optional): `pip install git+https://github.com/bkerler/edl.git` (or standalone CLI in `tools/edl/`).

### 3. Run Locally, Test & Build Windows `.exe`
```bat
python -m unittest discover -s tests -v
python main.py
```
To build locally on Windows:
```bat
pyinstaller --clean --noconfirm AyoubServiceTool.spec
```
To build and publish automatically on GitHub Actions (including `Ayoub_Service_Tool.exe`, `Ayoub_Service_Tool_Windows_Portable.zip`, and `SHA256SUMS.txt`), push to `main` or push a release tag such as `v9.0.0`. See [GITHUB_WINDOWS_RELEASE.md](GITHUB_WINDOWS_RELEASE.md).

## Open-Source Attribution

| Tool / Library | License | Installation |
| :--- | :--- | :--- |
| Android SDK Platform-Tools (`adb`, `fastboot`) | Apache-2.0 | `winget install Google.PlatformTools` or `tools/platform-tools/` |
| Heimdall | MIT | Place `heimdall.exe` in `tools/heimdall/` |
| scrcpy | Apache-2.0 | Place `scrcpy.exe` in `tools/scrcpy/` |
| payload-dumper-go | Apache-2.0 | Place `payload-dumper-go.exe` in `tools/payload-dumper-go/` |
| mtkclient | GPL-3.0 | `pip install git+https://github.com/bkerler/mtkclient.git` |
| edl | GPL-3.0 | `pip install git+https://github.com/bkerler/edl.git` |
| spd_dump | GPL | Place `spd_dump.exe` in `tools/spd_dump/` |
| pywebview / pyserial / pyusb | BSD-3-Clause | Installed via `requirements.txt` |
