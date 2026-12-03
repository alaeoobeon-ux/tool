# Ayoub Flash Tool — Android Service & Diagnostic Utility (AK Digital)

An educational, open-source Windows desktop utility built with **Python 3.10+** and **PyWebView** for inspecting Android device diagnostics, backing up your own partitions, and restoring official manufacturer stock firmware on devices you own.

## Scope & Legal Disclaimer

> **This tool is for servicing devices you OWN. You confirm legal ownership. Flashing firmware can brick your device if wrong files are used. The author assumes no liability for damage or misuse.**

- **In scope**: Read-only diagnostics (`adb`, `fastboot`, `heimdall print-pit`, `mtkclient printgpt`, `edl printgpt`, `spd_dump --print-chip-info` / `--print-gpt`), personal partition backups, official stock firmware restoration, and submitting an existing official Huawei OEM unlock code.
- **Strictly out of scope**: Factory Reset Protection (FRP) bypass, vulnerability/CVE exploitation, and unauthorized bootloader unlocking.
- Acceptance of the Terms of Use is stored locally in `%APPDATA%/AyoubServiceTool/legal_accepted.txt` and enforced before any write or backup operation.

## Installation

### 1. Python Environment (Windows 10/11)
```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. External Open-Source Binaries
Place the official binaries inside `tools/` (or add them to your Windows `PATH`):
- **Google Android SDK Platform-Tools** (`adb.exe`, `fastboot.exe`): install via `winget install -e --id Google.PlatformTools` or download from [Android Developers](https://developer.android.com/tools) into `tools/platform-tools/`.
- **Heimdall** (`heimdall.exe`): place in `tools/heimdall/` ([Benjamin-Dobell/Heimdall](https://github.com/benjamin-dobell/heimdall)).
- **spd_dump** (`spd_dump.exe`): place in `tools/spd_dump/`.
- **mtkclient** (optional): `pip install git+https://github.com/bkerler/mtkclient.git` ([bkerler/mtkclient](https://github.com/bkerler/mtkclient)).
- **edl** (optional): `pip install git+https://github.com/bkerler/edl.git`.

### 3. Run Locally or Build `.exe`
```bat
python main.py
```
To build a standalone Windows executable automatically, push this repository to GitHub and trigger **Build Ayoub Service Tool (Windows EXE)** in the **Actions** tab, or run `pyinstaller --clean AyoubServiceTool.spec` locally.

## Process Manager (AK Process Manager v2)

All synchronous and streamed external-tool calls share one operation slot. The manager enforces monotonic timeouts, supports cancellation through the existing Stop action, and attempts to terminate child process trees when an operation is stopped or times out. The live progress payload keeps the existing `running`, `percent`, and `stage` fields and adds a `status` field.

Run the process-manager regression tests from the project root:

```bat
python -m unittest discover -s tests -v
```

See [PROCESS_MANAGER_V2.md](PROCESS_MANAGER_V2.md) for implementation details and current verification limits.

## Troubleshooting
- **Device not detected**: Install official OEM USB drivers (Google USB Driver, Samsung USB Driver, MediaTek VCOM, Qualcomm QDLoader 9008, Unisoc USB Driver) and ensure USB Debugging is enabled for ADB.
- **`pyusb` backend error on Windows**: Install `libusb` / WinUSB driver via Zadig for raw USB interfaces when using `spd_dump` or `pyusb` detection.
- **Huawei unlock codes**: Huawei stopped issuing new official bootloader unlock codes in 2018; the Huawei OEM unlock field only submits an official code you already possess.

## Open-Source Attribution

| Tool / Library | Repository / Source | License | Installation |
| :--- | :--- | :--- | :--- |
| Android SDK Platform-Tools | [developer.android.com/tools](https://developer.android.com/tools) | Apache-2.0 | `winget install Google.PlatformTools` or `tools/platform-tools/` |
| Heimdall | [Benjamin-Dobell/Heimdall](https://github.com/benjamin-dobell/heimdall) | MIT | Place `heimdall.exe` in `tools/heimdall/` |
| mtkclient | [bkerler/mtkclient](https://github.com/bkerler/mtkclient) | GPL-3.0 | `pip install git+https://github.com/bkerler/mtkclient.git` |
| edl | [bkerler/edl (AUR metadata)](https://aur.archlinux.org/packages/edl-git?all_deps=1) | GPL-3.0 | `pip install git+https://github.com/bkerler/edl.git` |
| spd_dump | [Reference docs](https://github.com/johannhipp/lenovo-tab-m10-unbrick/blob/master/README.md) | GPL | Place `spd_dump.exe` in `tools/spd_dump/` |
| pywebview | [r0x0r/pywebview](https://github.com/r0x0r/pywebview?ref=www.awesomepython.org) | BSD-3-Clause | `pip install pywebview==5.3.2` |
| pyserial | [pyserial/pyserial](https://github.com/pyserial/pyserial) | BSD-3-Clause | `pip install pyserial==3.5` |
| pyusb | [pyusb/pyusb](https://github.com/pyusb/pyusb) | BSD-3-Clause | `pip install pyusb==1.2.1` |

## Phase 4 — Sensitive Data Protection

The application now uses a centralized redaction layer for live logs, exported logs, and rotating local JSONL activity records. See `SECURITY_DATA_PROTECTION_PHASE4.md` for implementation details, storage locations, verification, and limitations.

## Phase 5 — Device Safety & Firmware Preflight

This phase adds read-only ADB/Fastboot device discovery, firmware file integrity checks (including SHA-256), and strict XML syntax/DTD checks for Qualcomm QFIL inputs. See `SECURITY_DEVICE_SAFETY_PHASE5.md` for implemented safeguards, test commands, and limitations. Firmware/device compatibility remains unverified unless a trusted OEM manifest/catalog is integrated in a future phase.
