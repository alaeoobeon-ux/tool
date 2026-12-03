# AK Professional — Phase 4: Sensitive Data Protection

## Implemented

- Added `backend/security_logging.py` as the central privacy-aware logging layer.
- Redacts common credential fields (password, token, secret, unlock code/key, authorization, API key).
- Redacts Fastboot OEM unlock codes and common labeled device identifiers (IMEI, MEID, serial, device ID).
- Redacts standalone 15-digit IMEI-like values.
- Writes structured JSON Lines activity records to the per-user application data directory:
  - Windows: `%LOCALAPPDATA%/AyoubServiceTool/logs/activity.jsonl` (falls back to `%APPDATA%`).
  - macOS: `~/Library/Application Support/AyoubServiceTool/logs/activity.jsonl`.
  - Linux: `$XDG_STATE_HOME/AyoubServiceTool/logs/activity.jsonl` or `~/.local/state/...`.
- Rotates the activity log at 2 MB with five backups.
- Restricts the log directory to owner access on POSIX systems where chmod is supported.
- Routes the live UI log through the same redaction layer.
- Re-redacts and size-limits exported logs in the Python bridge.
- Bounds the in-memory UI log queue to 5,000 entries.

## Verification

Run:

```bash
python -m unittest discover -s tests -v
python -m compileall -q .
```

Phase 4 verification in the development environment:
- 12 unit tests passed.
- Python compileall passed.

## Security limitations

- Redaction is pattern-based, not a guarantee that every possible secret or identifier format is detected.
- Local activity logs are not encrypted. They rely on the current user's filesystem permissions.
- Logs may still contain non-secret diagnostic information such as model names, operation names, and sanitized command summaries.
- Do not enter passwords, unlock codes, tokens, or private account data into free-form diagnostic fields.
- Windows ACL behavior and packaged EXE behavior still require validation on a real Windows test machine.
- This phase does not implement a cryptographic audit log or tamper-proof evidence storage.

## Files changed

- `backend/security_logging.py` (new)
- `backend/runner.py`
- `backend/bridge.py`
- `tests/test_security_logging.py` (new)
