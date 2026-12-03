"""ADB and Fastboot diagnostics, reboot, sideload, and official stock image flashing."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict

from backend.legal_gate import require_legal_and_ownership
from backend.input_security import validate_partition_name, validate_existing_file
from backend.device_safety import inspect_firmware_file
from backend.runner import (
    CAPTURES_DIR,
    make_response,
    push_log,
    resolve_tool,
    run_sync,
    start_streamed_process,
)


def _adb_bin() -> str | None:
    return resolve_tool(["platform-tools", ""], ["adb.exe", "adb"])


def _fastboot_bin() -> str | None:
    return resolve_tool(["platform-tools", ""], ["fastboot.exe", "fastboot"])


def adb_info() -> Dict[str, Any]:
    """Read connected ADB device properties via adb devices -l and adb shell getprop."""
    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb executable not found in ./tools/platform-tools/ or PATH.")

    dev_res = run_sync([adb, "devices", "-l"], timeout=15)
    if not dev_res["success"]:
        return dev_res

    props = {
        "model": "ro.product.model",
        "android_version": "ro.build.version.release",
        "sdk": "ro.build.version.sdk",
        "bootloader": "ro.bootloader",
        "abi": "ro.product.cpu.abi",
        "security_patch": "ro.build.version.security_patch",
    }
    parsed: Dict[str, str] = {}
    for key, prop in props.items():
        res = run_sync([adb, "shell", "getprop", prop], timeout=15)
        parsed[key] = res["output"].strip() if res["success"] else "Unknown"

    push_log("OK", f"Device info read: {parsed.get('model')} (Android {parsed.get('android_version')})")
    return make_response(True, output="ADB device properties retrieved.", data=parsed)


def reboot_mode(mode: str) -> Dict[str, Any]:
    """Reboot ADB device into normal system, recovery, bootloader, or download mode."""
    allowed = {"system", "recovery", "bootloader", "download"}
    if not isinstance(mode, str) or mode not in allowed:
        return make_response(False, error=f"Unsupported reboot mode '{mode}'. Allowed: {sorted(allowed)}")

    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb executable not found in ./tools/platform-tools/ or PATH.")

    cmd = [adb, "reboot"] if mode == "system" else [adb, "reboot", mode]
    return run_sync(cmd, timeout=30)


def check_bootloader() -> Dict[str, Any]:
    """Check Fastboot unlocked and secure variables (read-only)."""
    fb = _fastboot_bin()
    if not fb:
        return make_response(False, error="fastboot executable not found in ./tools/platform-tools/ or PATH.")

    r1 = run_sync([fb, "getvar", "unlocked"], timeout=20)
    r2 = run_sync([fb, "getvar", "secure"], timeout=20)
    combined = "\n".join(filter(None, [r1["output"], r1["error"], r2["output"], r2["error"]]))
    return make_response(r1["success"] or r2["success"], output=combined, data={"unlocked": r1, "secure": r2})


def fastboot_flash(
    partition: str,
    image_path: str,
    disable_verity: bool = False,
    ownership_confirmed: bool = False,
    expected_sha256: str = "",
) -> Dict[str, Any]:
    """Flash an official stock .img file to a specified partition via fastboot."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate

    fb = _fastboot_bin()
    if not fb:
        return make_response(False, error="fastboot executable not found in ./tools/platform-tools/ or PATH.")

    valid_part, part = validate_partition_name(partition)
    if not valid_part:
        return make_response(False, error=part)
    valid_img, img, image_report = inspect_firmware_file(image_path, label="Firmware image", extensions={".img"}, expected_sha256=expected_sha256)
    if not valid_img:
        return make_response(False, error=img)
    push_log("INFO", f"Firmware preflight passed: {image_report['size_bytes']} bytes; SHA-256 {image_report['sha256']}")
    push_log("WARN", "Firmware/device compatibility has not been independently verified by AK Service Tool.")

    cmd = [fb, "flash"]
    if disable_verity:
        cmd.extend(["--disable-verity", "--disable-verification"])
    cmd.extend([part, img])
    return start_streamed_process(cmd, f"Fastboot Flash ({part})", timeout=300)


def adb_sideload(zip_path: str, ownership_confirmed: bool = False) -> Dict[str, Any]:
    """Sideload an official OTA .zip package in recovery mode."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate

    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb executable not found in ./tools/platform-tools/ or PATH.")

    valid_pkg, pkg = validate_existing_file(zip_path, label="OTA package", extensions={".zip"})
    if not valid_pkg:
        return make_response(False, error=pkg)
    return start_streamed_process([adb, "sideload", pkg], "ADB Sideload OTA", timeout=300)


def adb_list_apps() -> Dict[str, Any]:
    """List third-party installed packages via adb shell pm list packages -3."""
    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb executable not found in ./tools/platform-tools/ or PATH.")
    return run_sync([adb, "shell", "pm", "list", "packages", "-3"], timeout=30)


def adb_battery() -> Dict[str, Any]:
    """Read battery telemetry via adb shell dumpsys battery."""
    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb executable not found in ./tools/platform-tools/ or PATH.")
    return run_sync([adb, "shell", "dumpsys", "battery"], timeout=30)


def adb_screenshot() -> Dict[str, Any]:
    """Capture a PNG screenshot from the device into captures/screen_<timestamp>.png."""
    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb executable not found in ./tools/platform-tools/ or PATH.")

    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    out_file = CAPTURES_DIR / f"screen_{time.strftime('%Y%m%d_%H%M%S')}.png"
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if sys.platform == "win32" else 0
    push_log("CMD", f"{adb} exec-out screencap -p > {out_file}")
    try:
        proc = subprocess.run([adb, "exec-out", "screencap", "-p"], capture_output=True, timeout=30, creationflags=creationflags)
        if proc.returncode != 0 or not proc.stdout:
            err = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
            push_log("ERR", err or "Failed to capture screenshot.")
            return make_response(False, error=err or "Failed to capture screenshot.")
        out_file.write_bytes(proc.stdout)
        push_log("OK", f"Screenshot saved to {out_file}")
        return make_response(True, output=f"Saved screenshot to {out_file}", data={"path": str(out_file)})
    except Exception as exc:
        push_log("ERR", str(exc))
        return make_response(False, error=str(exc))
