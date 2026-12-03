"""Pre-flight safety checks for user-supplied firmware and QFIL XML.

These checks validate local file integrity and syntax. They cannot prove that a
firmware image matches a connected handset; that requires trusted device metadata
and an authenticated OEM firmware manifest.
"""
from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Tuple

from backend.input_security import validate_existing_file

DEFAULT_MAX_FIRMWARE_BYTES = 8 * 1024 * 1024 * 1024
MAX_XML_BYTES = 20 * 1024 * 1024
_SHA256_RE = re.compile(r"^[a-fA-F0-9]{64}$")


def sha256_file(path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while True:
            chunk = stream.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def inspect_firmware_file(
    value: object,
    *,
    label: str = "Firmware image",
    extensions: Optional[Iterable[str]] = None,
    max_bytes: int = DEFAULT_MAX_FIRMWARE_BYTES,
    expected_sha256: str = "",
) -> Tuple[bool, str, Dict[str, Any]]:
    """Validate a non-empty bounded firmware file and optionally compare SHA-256."""
    ok, resolved = validate_existing_file(
        value,
        label=label,
        extensions=extensions,
        max_bytes=max_bytes,
    )
    if not ok:
        return False, resolved, {}
    path = Path(resolved)
    try:
        size = path.stat().st_size
        if size <= 0:
            return False, f"{label} is empty.", {}
        digest = sha256_file(path)
        if expected_sha256:
            if not isinstance(expected_sha256, str) or not _SHA256_RE.fullmatch(expected_sha256):
                return False, "Expected SHA-256 must contain exactly 64 hexadecimal characters.", {}
            if digest.lower() != expected_sha256.lower():
                return False, f"{label} SHA-256 does not match the supplied checksum.", {
                    "sha256": digest,
                    "size_bytes": size,
                }
        return True, resolved, {
            "path": resolved,
            "size_bytes": size,
            "sha256": digest,
            "compatibility_verified": False,
            "warnings": [
                "File integrity was measured, but device model/chipset compatibility was not verified.",
                "Use firmware from the device manufacturer or an authorized source."
            ],
        }
    except OSError:
        return False, f"{label} could not be read for integrity verification.", {}


def validate_qfil_xml(value: object, *, label: str) -> Tuple[bool, str]:
    """Require bounded, well-formed XML and reject DTD/entity declarations."""
    ok, resolved = validate_existing_file(
        value, label=label, extensions={".xml"}, max_bytes=MAX_XML_BYTES
    )
    if not ok:
        return False, resolved
    try:
        raw = Path(resolved).read_bytes()
        if not raw.strip():
            return False, f"{label} is empty."
        upper = raw.upper()
        if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
            return False, f"{label} must not contain DTD or entity declarations."
        ET.fromstring(raw)
        return True, resolved
    except (OSError, ET.ParseError, ValueError):
        return False, f"{label} is not valid, readable XML."


def parse_adb_devices(output: str) -> list[Dict[str, str]]:
    """Parse `adb devices -l` into serial/state records, ignoring headers."""
    devices: list[Dict[str, str]] = []
    for raw_line in str(output).splitlines():
        line = raw_line.strip()
        if not line or line.lower().startswith("list of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) >= 2 and parts[1] in {"device", "unauthorized", "offline", "recovery", "sideload"}:
            devices.append({"serial": parts[0], "state": parts[1], "transport": "ADB"})
    return devices


def parse_fastboot_devices(output: str) -> list[Dict[str, str]]:
    """Parse `fastboot devices -l` into serial/state records."""
    devices: list[Dict[str, str]] = []
    for raw_line in str(output).splitlines():
        parts = raw_line.strip().split()
        if len(parts) >= 2 and parts[1].lower().startswith("fastboot"):
            devices.append({"serial": parts[0], "state": "fastboot", "transport": "Fastboot"})
    return devices
