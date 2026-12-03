"""Backend-owned single-use, time-bounded approval tokens for sensitive device actions."""

from __future__ import annotations

import secrets
import threading
import time
from typing import Dict, Tuple

TOKEN_TTL_SECONDS = 60.0
_LOCK = threading.Lock()
_TOKENS: Dict[str, Tuple[str, float]] = {}


def _prune_expired(now: float) -> None:
    expired = [tok for tok, (_op, exp) in _TOKENS.items() if exp < now]
    for tok in expired:
        _TOKENS.pop(tok, None)


def issue_token(operation: str) -> str:
    """Issue a single-use approval token scoped to one operation name."""
    clean_op = (operation or "").strip()
    if not clean_op:
        raise ValueError("Operation name is required to issue an approval token.")
    now = time.monotonic()
    token = secrets.token_urlsafe(24)
    with _LOCK:
        _prune_expired(now)
        _TOKENS[token] = (clean_op, now + TOKEN_TTL_SECONDS)
    return token


def consume_token(token: str, operation: str) -> bool:
    """Validate and consume a single-use token for the exact operation."""
    if not isinstance(token, str) or not token.strip():
        return False
    now = time.monotonic()
    with _LOCK:
        _prune_expired(now)
        entry = _TOKENS.pop(token.strip(), None)
        if not entry:
            return False
        scoped_op, expires_at = entry
        return scoped_op == (operation or "").strip() and expires_at >= now
