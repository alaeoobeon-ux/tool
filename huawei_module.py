"""Huawei HiSilicon Kirin standard Fastboot diagnostics, official OEM unlock code, and stock flash."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from backend.legal_gate import require_legal_and_ownership
from backend.input_security import validate_partition_name, validate_existing_file
from backend.device_safety import inspect_firmware_file
from backend.runner import (
    make_response,
    push_log,
    resolve_tool,
    run_sync,
    start_streamed_process,
)


def _fastboot_bin() -> str | None:
    return resolve_tool(["platform-tools", ""], ["fastboot.exe", "fastboot"])


def hw_detect() -> Dict[str, Any]:
    """Detect Huawei device in Fastboot mode and read oem get-bootinfo."""
    fb = _fastboot_bin()
    if not fb:
        return make_response(False, error="fastboot executable not found in ./tools/platform-tools/ or PATH.")

    dev = run_sync([fb, "devices", "-l"], timeout=20)
    bootinfo = run_sync([fb, "oem", "get-bootinfo"], timeout=20)
    combined = "\n".join(filter(None, [dev["output"], bootinfo["output"], bootinfo["error"]]))
    return make_response(dev["success"], output=combined, data={"devices": dev["output"], "bootinfo": bootinfo["output"] or bootinfo["error"]})


def hw_read_info() -> Dict[str, Any]:
    """Read Huawei product model, build number, and PSID via standard fastboot OEM commands."""
    fb = _fastboot_bin()
    if not fb:
        return make_response(False, error="fastboot executable not found in ./tools/platform-tools/ or PATH.")

    queries = {
        "product_model": ["oem", "get-product-model"],
        "build_number": ["oem", "get-build-number"],
        "psid": ["oem", "get-psid"],
    }
    info: Dict[str, str] = {}
    for key, args in queries.items():
        res = run_sync([fb, *args], timeout=20)
        info[key] = (res["output"] or res["error"]).strip()

    push_log("OK", "Huawei Fastboot device info retrieved.")
    return make_response(True, output="Huawei Fastboot info retrieved.", data=info)


def hw_official_unlock(unlock_code: str, ownership_confirmed: bool = False) -> Dict[str, Any]:
    """Submit a user-owned official Huawei OEM unlock code via fastboot oem unlock <CODE>."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate

    fb = _fastboot_bin()
    if not fb:
        return make_response(False, error="fastboot executable not found in ./tools/platform-tools/ or PATH.")

    if not isinstance(unlock_code, str):
        return make_response(False, error="Enter a valid alphanumeric official Huawei unlock code.")
    code = unlock_code.strip()
    if not code or len(code) > 128 or not code.isalnum():
        return make_response(False, error="Enter a valid alphanumeric official Huawei unlock code.")

    push_log("WARN", "Note: Huawei discontinued issuing new official unlock codes in 2018. Submitting user-provided code.")
    return run_sync([fb, "oem", "unlock", code], timeout=60)


def hw_flash_part(
    partition: str,
    image_path: str,
    ownership_confirmed: bool = False,
    expected_sha256: str = "",
) -> Dict[str, Any]:
    """Flash an official stock .img file to a Huawei partition via standard fastboot."""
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
    return start_streamed_process([fb, "flash", part, img], f"Huawei Fastboot Flash ({part})", timeout=300)


def hw_reboot(target: str = "system") -> Dict[str, Any]:
    """Reboot Huawei device from Fastboot to system, bootloader, or recovery."""
    fb = _fastboot_bin()
    if not fb:
        return make_response(False, error="fastboot executable not found in ./tools/platform-tools/ or PATH.")

    if target == "bootloader":
        return run_sync([fb, "reboot-bootloader"], timeout=30)
    if target == "recovery":
        return run_sync([fb, "reboot", "recovery"], timeout=30)
    if target != "system":
        return make_response(False, error="Unsupported reboot target. Allowed: system, recovery, bootloader.")
    return run_sync([fb, "reboot"], timeout=30)
