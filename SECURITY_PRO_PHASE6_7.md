# AK Professional — Phase 6 & Phase 7 Upgrade

## Phase 6: Offline Frontend Hardening & Backend Approval Tokens
- Removed remote Tailwind CDN (`https://cdn.tailwindcss.com/3.4.17`) and external Google Fonts, closing Critical Audit Finding **F-01**.
- Built 100% local `frontend/styles.css` and `frontend/app.js` with a strict Content Security Policy (`default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'none';`).
- Replaced all dynamic `innerHTML` rendering with DOM `createElement` / `textContent`.
- Added `backend/approval_tokens.py` issuing single-use, 60-second, operation-scoped approval tokens consumed by `BridgeAPI` on sensitive write/backup actions.
- Wired `BridgeAPI.device_preflight()` and optional `expected_sha256` checksum verification directly into the UI.

## Phase 7: New Open-Source Integrations & Professional Diagnostics
- **scrcpy** (Apache-2.0, `Genymobile/scrcpy`): Live USB screen mirror (`--stay-awake`) and MP4 screen recording into `captures/`.
- **payload-dumper-go** (Apache-2.0, `ssut/payload-dumper-go`): Read-only OTA partition listing and official stock `.img` extraction from `payload.bin` / OTA `.zip`.
- **ADB Advanced Diagnostics**: Storage usage (`df -h`), thermal & RAM inspection, redacted `logcat` snapshot export, official `adb bugreport`, and local APK install.
- **Fastboot A/B Slot Manager**: `getvar current-slot`, `getvar all`, and validated `set_active a|b`.
- **Environment & Tools Health (`backend/tools_health.py`)**: Live detection of all bundled/PATH binaries and Python suites with license info.
- **CI Test Gate**: `.github/workflows/build_windows_exe.yml` now runs `compileall` and `unittest` before building `Ayoub_Service_Tool.exe`.
