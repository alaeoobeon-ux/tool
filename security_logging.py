"""Privacy-aware local logging for Ayoub Service Tool.

Logs are diagnostic records, not a place to store credentials or full device identifiers.
The logger redacts common secret patterns before data reaches disk or the UI.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
import threading
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

_APP_NAME = "AyoubServiceTool"
_LOCK = threading.RLock()
_LOGGER: logging.Logger | None = None

_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(password|passwd|token|secret|unlock[_ -]?code|unlock[_ -]?key|"
    r"authorization|api[_ -]?key)\b(\s*[:=]\s*)(['\"]?)([^,\s;'\"]+)"
)
_FASTBOOT_UNLOCK = re.compile(r"(?i)(\b(?:fastboot(?:\.exe)?\s+oem\s+unlock)\s+)([A-Za-z0-9]{4,})")
_SERIAL_LABEL = re.compile(
    r"(?i)\b(imei(?:\s*1|\s*2)?|meid|serial(?:\s*(?:number|no))?|device[_ -]?id)"
    r"(\s*[:=]\s*)([A-Za-z0-9-]{6,})"
)
_STANDALONE_IMEI = re.compile(r"(?<!\d)\d{15}(?!\d)")


def redact_sensitive_text(value: Any) -> str:
    """Redact common credentials and device identifiers from diagnostic text."""
    text = str(value)
    text = _SECRET_ASSIGNMENT.sub(lambda m: f"{m.group(1)}{m.group(2)}[REDACTED]", text)
    text = _FASTBOOT_UNLOCK.sub(r"\1[REDACTED]", text)
    text = _SERIAL_LABEL.sub(lambda m: f"{m.group(1)}{m.group(2)}[DEVICE-ID-REDACTED]", text)
    text = _STANDALONE_IMEI.sub("[DEVICE-ID-REDACTED]", text)
    return text[:20000]


def data_directory() -> Path:
    """Return the per-user application data directory."""
    if sys.platform == "win32":
        root = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        base = Path(root) if root else Path.home() / "AppData" / "Local"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    target = base / _APP_NAME / "logs"
    target.mkdir(parents=True, exist_ok=True)
    try:
        if os.name != "nt":
            target.chmod(0o700)
    except OSError:
        pass
    return target


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(record.created)),
            "level": record.levelname,
            "event": getattr(record, "event", "application_log"),
            "message": redact_sensitive_text(record.getMessage()),
        }
        return json.dumps(payload, ensure_ascii=False)


def get_logger() -> logging.Logger:
    global _LOGGER
    with _LOCK:
        if _LOGGER is not None:
            return _LOGGER
        logger = logging.getLogger("ayoub_service_tool")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if not logger.handlers:
            handler = RotatingFileHandler(
                data_directory() / "activity.jsonl", maxBytes=2 * 1024 * 1024,
                backupCount=5, encoding="utf-8"
            )
            handler.setFormatter(_JsonFormatter())
            logger.addHandler(handler)
        _LOGGER = logger
        return logger


def record_event(level: str, message: Any, event: str = "application_log") -> str:
    """Write a redacted event to the rotating local audit log and return safe text."""
    safe = redact_sensitive_text(message)
    logger = get_logger()
    numeric = getattr(logging, str(level).upper(), logging.INFO)
    logger.log(numeric, safe, extra={"event": str(event)[:80]})
    return safe


def log_file_path() -> str:
    return str(data_directory() / "activity.jsonl")
