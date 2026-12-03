"""Spreadtrum / Unisoc diagnostics, read-only GPT, backup, and stock flashing via spd_dump."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List

try:
    import usb.core
except ImportError:
    usb = None

from backend.legal_gate import require_legal_and_ownership
from backend.input_security import validate_partition_name, validate_existing_file
from backend.device_safety import inspect_firmware_file
from backend.runner import (
    BACKUPS_DIR,
    make_response,
    push_log,
    resolve_tool,
    run_sync,
    start_streamed_process,
)

SPD_VID = 0x1782
SPD_PIDS = {0x4D00, 0x5D00}


def _spd_bin() -> str | None:
    return resolve_tool(["spd_dump", ""], ["spd_dump.exe", "spd_dump"])


def spd_detect() -> Dict[str, Any]:
    """Scan USB bus via pyusb for Spreadtrum / Unisoc VID 1782 (PIDs 4D00 / 5D00)."""
    if usb is None:
        return make_response(False, error="pyusb is not installed.")
    found: List[Dict[str, str]] = []
    try:
        for dev in usb.core.find(find_all=True, idVendor=SPD_VID):
            if dev.idProduct in SPD_PIDS:
                found.append(
                    {
                        "vid_pid": f"{dev.idVendor:04X}:{dev.idProduct:04X}",
                        "bus": str(getattr(dev, "bus", "?")),
                        "address": str(getattr(dev, "address", "?")),
                    }
                )
        if found:
            push_log("OK", f"Detected {len(found)} Spreadtrum/Unisoc BSL/VCOM device(s).")
            return make_response(True, output=f"Detected {len(found)} SPD device(s).", data={"devices": found})
        msg = "No Spreadtrum/Unisoc device (VID 1782, PID 4D00/5D00) found."
        push_log("WARN", msg)
        return make_response(False, error=msg, data={"devices": []})
    except Exception as exc:
        push_log("ERR", f"pyusb scan failed: {exc}")
        return make_response(False, error=str(exc))


def spd_chip_info() -> Dict[str, Any]:
    """Read Unisoc / Spreadtrum chip and storage info (read-only)."""
    exe = _spd_bin()
    if not exe:
        return make_response(False, error="spd_dump executable not found in ./tools/spd_dump/ or PATH.")
    return run_sync([exe, "--print-chip-info"], timeout=60)


def spd_print_gpt() -> Dict[str, Any]:
    """Read Spreadtrum / Unisoc GPT partition table (read-only)."""
    exe = _spd_bin()
    if not exe:
        return make_response(False, error="spd_dump executable not found in ./tools/spd_dump/ or PATH.")
    return run_sync([exe, "--print-gpt"], timeout=60)


def spd_backup_all(ownership_confirmed: bool = False) -> Dict[str, Any]:
    """Backup all partitions on the user's own Unisoc device to backups/<timestamp>/."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate

    exe = _spd_bin()
    if not exe:
        return make_response(False, error="spd_dump executable not found in ./tools/spd_dump/ or PATH.")

    out_dir = BACKUPS_DIR / f"spd_{time.strftime('%Y%m%d_%H%M%S')}"
    out_dir.mkdir(parents=True, exist_ok=True)
    return start_streamed_process([exe, "--dump-all", "--out", str(out_dir)], "SPD Backup All Partitions", timeout=300)


def spd_flash(
    partition: str,
    image_path: str,
    ownership_confirmed: bool = False,
    expected_sha256: str = "",
) -> Dict[str, Any]:
    """Flash an official stock .img file to a Unisoc partition via spd_dump."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate

    exe = _spd_bin()
    if not exe:
        return make_response(False, error="spd_dump executable not found in ./tools/spd_dump/ or PATH.")

    valid_part, part = validate_partition_name(partition)
    if not valid_part:
        return make_response(False, error=part)
    valid_img, img, image_report = inspect_firmware_file(image_path, label="Firmware image", extensions={".img"}, expected_sha256=expected_sha256)
    if not valid_img:
        return make_response(False, error=img)
    push_log("INFO", f"Firmware preflight passed: {image_report['size_bytes']} bytes; SHA-256 {image_report['sha256']}")
    push_log("WARN", "Firmware/device compatibility has not been independently verified by AK Service Tool.")
    return start_streamed_process([exe, "w", part, img], f"SPD Stock Flash ({part})", timeout=300)


def spd_reboot() -> Dict[str, Any]:
    """Reset / reboot Spreadtrum / Unisoc device via spd_dump reset."""
    exe = _spd_bin()
    if not exe:
        return make_response(False, error="spd_dump executable not found in ./tools/spd_dump/ or PATH.")
    return run_sync([exe, "reset"], timeout=30)
