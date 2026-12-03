"""Legal Terms of Use gate persisted in %APPDATA%/AyoubServiceTool/legal_accepted.txt."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Dict, Any

from backend.runner import make_response, push_log

TERMS_TEXT = (
    "This tool is for servicing devices you OWN. You confirm legal ownership. "
    "Flashing firmware can brick your device if wrong files are used. "
    "The author assumes no liability for damage or misuse."
)


def _legal_file_path() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        base = Path(appdata) / "AyoubServiceTool"
    else:
        base = Path.home() / ".config" / "AyoubServiceTool"
    base.mkdir(parents=True, exist_ok=True)
    return base / "legal_accepted.txt"


def is_accepted() -> bool:
    """Return True if the user has already accepted the Terms of Use."""
    path = _legal_file_path()
    return path.is_file() and any(line.strip() == "ACCEPTED=TRUE" for line in path.read_text(encoding="utf-8", errors="ignore").splitlines())


def get_status() -> Dict[str, Any]:
    """Return current legal acceptance status and official terms text."""
    return make_response(
        True,
        data={
            "accepted": is_accepted(),
            "terms": TERMS_TEXT,
            "path": str(_legal_file_path()),
        },
    )


def accept_terms() -> Dict[str, Any]:
    """Persist user acceptance of the Terms of Use."""
    try:
        path = _legal_file_path()
        stamp = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
        path.write_text(f"ACCEPTED=TRUE\nTIMESTAMP={stamp}\n", encoding="utf-8")
        push_log("OK", "Terms of Use accepted and saved locally.")
        return make_response(True, output="Terms accepted.", data={"accepted": True})
    except Exception as exc:
        return make_response(False, error=f"Could not save acceptance record: {exc}")


def require_legal_and_ownership(ownership_confirmed: bool = True) -> Optional[Dict[str, Any]]:
    """Return an error response if Terms are not accepted or ownership was not confirmed."""
    if not is_accepted():
        msg = "Blocked: You must accept the Terms of Use before running flash or backup operations."
        push_log("ERR", msg)
        return make_response(False, error=msg)
    if ownership_confirmed is not True:
        msg = "Blocked: Explicit device ownership confirmation ('I own this device') is required."
        push_log("ERR", msg)
        return make_response(False, error=msg)
    return None
