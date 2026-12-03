"""Central validation helpers for untrusted UI/bridge inputs.

These checks reduce accidental and malformed input. They are not a substitute
for device-side authorization, firmware authenticity checks, or user consent.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, Optional, Tuple

_PARTITION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_COM_RE = re.compile(r"^COM[1-9][0-9]{0,3}$", re.IGNORECASE)


def validate_partition_name(value: object) -> Tuple[bool, str]:
    if not isinstance(value, str):
        return False, "Partition name must be text."
    part = value.strip()
    if not part or part in {".", ".."} or not _PARTITION_RE.fullmatch(part):
        return False, "Invalid partition name. Use 1-64 letters, numbers, dots, underscores or hyphens; the first character must be alphanumeric."
    return True, part


def validate_existing_file(
    value: object,
    *,
    label: str = "File",
    extensions: Optional[Iterable[str]] = None,
    max_bytes: Optional[int] = None,
) -> Tuple[bool, str]:
    if not isinstance(value, (str, Path)) or not str(value).strip():
        return False, f"{label} path is required."
    try:
        path = Path(value).expanduser().resolve(strict=True)
        if not path.is_file():
            return False, f"{label} must be an existing regular file."
        if extensions:
            allowed = {ext.lower() if ext.startswith(".") else f".{ext.lower()}" for ext in extensions}
            if path.suffix.lower() not in allowed:
                return False, f"{label} must use one of these extensions: {', '.join(sorted(allowed))}."
        if max_bytes is not None and path.stat().st_size > max_bytes:
            return False, f"{label} exceeds the maximum allowed size."
        return True, str(path)
    except (OSError, RuntimeError, ValueError):
        return False, f"{label} path is invalid or inaccessible."


def validate_optional_file(value: object, *, label: str, extensions: Optional[Iterable[str]] = None) -> Tuple[bool, str]:
    if value is None or value == "":
        return True, ""
    return validate_existing_file(value, label=label, extensions=extensions)


def validate_com_port(value: object) -> Tuple[bool, str]:
    if not isinstance(value, str) or not _COM_RE.fullmatch(value.strip()):
        return False, "Select a valid Windows COM port (for example COM4)."
    return True, value.strip().upper()
