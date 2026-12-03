"""Samsung Heimdall PIT reader, official stock firmware flasher, and modem AT diagnostics."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

try:
    import serial
except ImportError:
    serial = None

from backend.legal_gate import require_legal_and_ownership
from backend.input_security import validate_existing_file, validate_com_port
from backend.device_safety import inspect_firmware_file, DEFAULT_MAX_FIRMWARE_BYTES
from backend.runner import (
    make_response,
    push_log,
    resolve_tool,
    run_sync,
    start_streamed_process,
)


def _heimdall_bin() -> str | None:
    return resolve_tool(["heimdall", ""], ["heimdall.exe", "heimdall"])


def sam_mtp_info() -> Dict[str, Any]:
    """Read Samsung partition information table (PIT) via Heimdall without rebooting."""
    hd = _heimdall_bin()
    if not hd:
        return make_response(False, error="heimdall executable not found in ./tools/heimdall/ or PATH.")
    return run_sync([hd, "print-pit", "--no-reboot"], timeout=60)


def sam_flash(
    slots: Dict[str, str],
    no_reboot: bool = False,
    ownership_confirmed: bool = False,
) -> Dict[str, Any]:
    """Flash official Samsung firmware partition files via Heimdall."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate

    hd = _heimdall_bin()
    if not hd:
        return make_response(False, error="heimdall executable not found in ./tools/heimdall/ or PATH.")

    if not isinstance(slots, dict) or len(slots) > 8:
        return make_response(False, error="Samsung firmware slots must be a valid mapping with at most 8 entries.")
    cmd = [hd, "flash"]
    added = 0
    for slot_name, file_path in slots.items():
        if not isinstance(slot_name, str) or not isinstance(file_path, str):
            return make_response(False, error="Samsung firmware slots must be text values.")
        clean_slot = slot_name.strip().upper()
        clean_path = file_path.strip()
        if clean_slot not in {"BL", "AP", "CP", "CSC", "USERDATA", "BOOT", "RECOVERY", "SYSTEM"}:
            return make_response(False, error=f"Unsupported Samsung firmware slot: {clean_slot}")
        if clean_path:
            valid_file, resolved_file, file_report = inspect_firmware_file(clean_path, label=f"{clean_slot} firmware file", max_bytes=DEFAULT_MAX_FIRMWARE_BYTES)
            if not valid_file:
                return make_response(False, error=resolved_file)
            push_log("INFO", f"{clean_slot} firmware preflight passed: {file_report['size_bytes']} bytes; SHA-256 {file_report['sha256']}")
            cmd.extend([f"--{clean_slot}", resolved_file])
            added += 1

    if added == 0:
        return make_response(False, error="Provide at least one valid official firmware file.")

    if no_reboot:
        cmd.append("--no-reboot")

    return start_streamed_process(cmd, "Samsung Heimdall Stock Flash", timeout=300)


def sam_download() -> Dict[str, Any]:
    """Reboot connected ADB Samsung device into Download Mode."""
    adb = resolve_tool(["platform-tools", ""], ["adb.exe", "adb"])
    if not adb:
        return make_response(False, error="adb not found. Enter Download Mode manually via hardware keys.")
    return run_sync([adb, "reboot", "download"], timeout=30)


def sam_diag(com_port: str) -> Dict[str, Any]:
    """Send read-only AT+DEVCONINFO diagnostic query to a Samsung USB Modem COM port."""
    if serial is None:
        return make_response(False, error="pyserial is not installed.")
    valid_port, port = validate_com_port(com_port)
    if not valid_port:
        return make_response(False, error=port)

    com_port = port
    push_log("CMD", f"AT+DEVCONINFO -> {com_port} (115200 8N1)")
    try:
        with serial.Serial(com_port, baudrate=115200, timeout=3) as ser:
            ser.write(b"AT+DEVCONINFO\r\n")
            raw = ser.read(2048).decode("utf-8", errors="replace").strip()
        if raw:
            push_log("OK", raw)
            return make_response(True, output=raw, data={"port": com_port, "response": raw})
        msg = f"No AT response received on {com_port}."
        push_log("WARN", msg)
        return make_response(False, error=msg)
    except Exception as exc:
        push_log("ERR", f"Serial error on {com_port}: {exc}")
        return make_response(False, error=str(exc))
