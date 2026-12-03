"""Open-source diagnostics & service utilities: scrcpy, payload-dumper-go, ADB health, Fastboot A/B."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, Dict

from backend.input_security import validate_existing_file, validate_partition_name
from backend.legal_gate import require_legal_and_ownership
from backend.runner import (
    BACKUPS_DIR,
    CAPTURES_DIR,
    make_response,
    push_log,
    resolve_tool,
    run_sync,
    start_streamed_process,
)
from backend.security_logging import redact_sensitive_text


def _adb_bin() -> str | None:
    return resolve_tool(["platform-tools", ""], ["adb.exe", "adb"])


def _fastboot_bin() -> str | None:
    return resolve_tool(["platform-tools", ""], ["fastboot.exe", "fastboot"])


def _scrcpy_bin() -> str | None:
    return resolve_tool(["scrcpy", ""], ["scrcpy.exe", "scrcpy"])


def _payload_dumper_bin() -> str | None:
    return resolve_tool(["payload-dumper-go", ""], ["payload-dumper-go.exe", "payload-dumper-go"])


# --- scrcpy (Apache-2.0) ---
def scrcpy_mirror(stay_awake: bool = True) -> Dict[str, Any]:
    """Launch live USB screen mirroring & touch control via open-source scrcpy."""
    exe = _scrcpy_bin()
    if not exe:
        return make_response(False, error="scrcpy not found in ./tools/scrcpy/ or PATH.")
    cmd = [exe, "--window-title", "Ayoub Service Tool — scrcpy Live Mirror"]
    if stay_awake:
        cmd.append("--stay-awake")
    return start_streamed_process(cmd, "scrcpy Live Screen Mirror", timeout=1800)


def scrcpy_record() -> Dict[str, Any]:
    """Mirror and record the connected Android screen to captures/scrcpy_<timestamp>.mp4."""
    exe = _scrcpy_bin()
    if not exe:
        return make_response(False, error="scrcpy not found in ./tools/scrcpy/ or PATH.")
    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    out_file = CAPTURES_DIR / f"scrcpy_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
    cmd = [exe, "--stay-awake", "--record", str(out_file)]
    return start_streamed_process(cmd, f"scrcpy Screen Recording ({out_file.name})", timeout=1800)


# --- payload-dumper-go (Apache-2.0) ---
def payload_list(payload_path: str) -> Dict[str, Any]:
    """List partitions inside an official OTA payload.bin or OTA .zip archive (read-only)."""
    exe = _payload_dumper_bin()
    if not exe:
        return make_response(False, error="payload-dumper-go not found in ./tools/payload-dumper-go/ or PATH.")
    ok, resolved = validate_existing_file(payload_path, label="OTA payload file", extensions={".bin", ".zip"})
    if not ok:
        return make_response(False, error=resolved)
    return run_sync([exe, "-l", resolved], timeout=120)


def payload_extract(
    payload_path: str,
    partitions: str = "",
    ownership_confirmed: bool = False,
) -> Dict[str, Any]:
    """Extract official stock .img files from an OTA payload.bin / .zip into backups/ota_<ts>/."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate

    exe = _payload_dumper_bin()
    if not exe:
        return make_response(False, error="payload-dumper-go not found in ./tools/payload-dumper-go/ or PATH.")

    ok, resolved = validate_existing_file(payload_path, label="OTA payload file", extensions={".bin", ".zip"})
    if not ok:
        return make_response(False, error=resolved)

    out_dir = BACKUPS_DIR / f"ota_{time.strftime('%Y%m%d_%H%M%S')}"
    out_dir.mkdir(parents=True, exist_ok=True)

    cmd = [exe, "-o", str(out_dir)]
    clean_parts = (partitions or "").strip()
    if clean_parts:
        validated = []
        for raw_p in clean_parts.split(","):
            ok_p, part_name = validate_partition_name(raw_p.strip())
            if not ok_p:
                return make_response(False, error=part_name)
            validated.append(part_name)
        cmd.extend(["-p", ",".join(validated)])
    cmd.append(resolved)
    return start_streamed_process(cmd, f"Extract Official OTA Payload -> {out_dir.name}", timeout=600)


# --- ADB Advanced Diagnostics ---
def adb_storage_health() -> Dict[str, Any]:
    """Inspect mounted partition storage usage via adb shell df -h."""
    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb not found in ./tools/platform-tools/ or PATH.")
    return run_sync([adb, "shell", "df", "-h"], timeout=30)


def adb_thermal_mem() -> Dict[str, Any]:
    """Read Android thermal zones and memory overview (read-only diagnostics)."""
    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb not found in ./tools/platform-tools/ or PATH.")
    r1 = run_sync([adb, "shell", "dumpsys", "thermalservice"], timeout=30)
    r2 = run_sync([adb, "shell", "cat", "/proc/meminfo"], timeout=20)
    combined = "\n--- MEMINFO ---\n".join(filter(None, [r1.get("output", ""), r2.get("output", "")]))
    return make_response(r1["success"] or r2["success"], output=combined)


def adb_logcat_snapshot() -> Dict[str, Any]:
    """Capture last 300 lines of logcat into captures/logcat_<timestamp>.txt (redacted)."""
    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb not found in ./tools/platform-tools/ or PATH.")
    res = run_sync([adb, "logcat", "-d", "-t", "300"], timeout=30)
    if not res["success"]:
        return res
    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    out_file = CAPTURES_DIR / f"logcat_{time.strftime('%Y%m%d_%H%M%S')}.txt"
    out_file.write_text(redact_sensitive_text(res.get("output", "")), encoding="utf-8")
    push_log("OK", f"Redacted logcat snapshot saved to {out_file}")
    return make_response(True, output=f"Saved logcat snapshot to {out_file}", data={"path": str(out_file)})


def adb_bugreport() -> Dict[str, Any]:
    """Generate an official Android diagnostic bugreport archive into captures/."""
    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb not found in ./tools/platform-tools/ or PATH.")
    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    out_zip = CAPTURES_DIR / f"bugreport_{time.strftime('%Y%m%d_%H%M%S')}.zip"
    return start_streamed_process([adb, "bugreport", str(out_zip)], "ADB Diagnostic Bugreport", timeout=600)


def adb_install_apk(apk_path: str, ownership_confirmed: bool = False) -> Dict[str, Any]:
    """Install a local .apk file onto the user's connected Android device via adb install -r."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate
    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb not found in ./tools/platform-tools/ or PATH.")
    ok, resolved = validate_existing_file(apk_path, label="APK package", extensions={".apk"})
    if not ok:
        return make_response(False, error=resolved)
    return start_streamed_process([adb, "install", "-r", resolved], f"ADB Install APK ({Path(resolved).name})", timeout=300)


# --- Fastboot A/B Slot Manager ---
def fastboot_slot_info() -> Dict[str, Any]:
    """Read current A/B slot and slot count via fastboot getvar (read-only)."""
    fb = _fastboot_bin()
    if not fb:
        return make_response(False, error="fastboot not found in ./tools/platform-tools/ or PATH.")
    r1 = run_sync([fb, "getvar", "current-slot"], timeout=20)
    r2 = run_sync([fb, "getvar", "slot-count"], timeout=20)
    combined = "\n".join(filter(None, [r1["output"], r1["error"], r2["output"], r2["error"]]))
    return make_response(r1["success"] or r2["success"], output=combined)


def fastboot_getvar_all() -> Dict[str, Any]:
    """Dump all read-only Fastboot bootloader variables."""
    fb = _fastboot_bin()
    if not fb:
        return make_response(False, error="fastboot not found in ./tools/platform-tools/ or PATH.")
    return run_sync([fb, "getvar", "all"], timeout=30)


def fastboot_set_active(slot: str, ownership_confirmed: bool = False) -> Dict[str, Any]:
    """Switch active A/B boot slot ('a' or 'b' only) via fastboot set_active."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate
    clean_slot = (slot or "").strip().lower()
    if clean_slot not in {"a", "b"}:
        return make_response(False, error="Slot must be strictly 'a' or 'b'.")
    fb = _fastboot_bin()
    if not fb:
        return make_response(False, error="fastboot not found in ./tools/platform-tools/ or PATH.")
    return run_sync([fb, "set_active", clean_slot], timeout=30)
