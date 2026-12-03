"""Legitimate Android localization (Arabization / locale config), Wireless ADB, APK backup, and system diagnostics."""

from __future__ import annotations

import ipaddress
import re
import time
from pathlib import Path
from typing import Any, Dict

from backend.legal_gate import require_legal_and_ownership
from backend.runner import (
    BACKUPS_DIR,
    make_response,
    push_log,
    resolve_tool,
    run_sync,
    start_streamed_process,
)

# Strictly allowlisted BCP-47 locale tags for safe device localization
ALLOWED_LOCALES = {
    "ar-SA": "Arabic (Saudi Arabia)",
    "ar-SY": "Arabic (Syria)",
    "ar-EG": "Arabic (Egypt)",
    "ar-AE": "Arabic (UAE)",
    "ar-JO": "Arabic (Jordan)",
    "en-US": "English (United States)",
    "en-GB": "English (United Kingdom)",
    "tr-TR": "Turkish (Turkey)",
    "fr-FR": "French (France)",
    "de-DE": "German (Germany)",
}

_PACKAGE_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$")


def _adb_bin() -> str | None:
    return resolve_tool(["platform-tools", ""], ["adb.exe", "adb"])


def validate_package_name(package_name: object) -> tuple[bool, str]:
    if not isinstance(package_name, str):
        return False, "Package name must be a string."
    pkg = package_name.strip()
    if not pkg or len(pkg) > 160 or not _PACKAGE_RE.fullmatch(pkg):
        return False, "Invalid Android package name format (example: jp.co.c_lis.ccl.morelocale)."
    return True, pkg


def adb_get_locale() -> Dict[str, Any]:
    """Read current Android locale properties (read-only)."""
    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb executable not found in ./tools/platform-tools/ or PATH.")
    r1 = run_sync([adb, "shell", "getprop", "persist.sys.locale"], timeout=15)
    r2 = run_sync([adb, "shell", "getprop", "ro.product.locale"], timeout=15)
    r3 = run_sync([adb, "shell", "settings", "get", "system", "system_locales"], timeout=15)
    data = {
        "persist_sys_locale": r1.get("output", "").strip(),
        "ro_product_locale": r2.get("output", "").strip(),
        "system_locales": r3.get("output", "").strip(),
    }
    push_log("OK", f"Current locale: {data}")
    return make_response(True, output="Device locale properties read.", data=data)


def adb_set_locale(locale_code: str, ownership_confirmed: bool = False) -> Dict[str, Any]:
    """Apply an official BCP-47 locale (e.g., ar-SA for Arabic) via standard ADB settings."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate

    code = (locale_code or "").strip()
    if code not in ALLOWED_LOCALES:
        return make_response(False, error=f"Unsupported locale '{code}'. Allowed: {sorted(ALLOWED_LOCALES)}")

    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb executable not found in ./tools/platform-tools/ or PATH.")

    r1 = run_sync([adb, "shell", "settings", "put", "system", "system_locales", code], timeout=20)
    r2 = run_sync([adb, "shell", "setprop", "persist.sys.locale", code], timeout=20)
    push_log(
        "INFO",
        f"Applied locale {code} ({ALLOWED_LOCALES[code]}). Note: some OEM ROMs require a reboot or a locale app with CHANGE_CONFIGURATION permission.",
    )
    return make_response(
        r1["success"] or r2["success"],
        output=f"Locale command sent for {code}. Reboot device if UI does not refresh immediately.",
        data={"locale": code, "settings_ok": r1["success"], "setprop_ok": r2["success"]},
    )


def adb_grant_locale_permission(package_name: str, ownership_confirmed: bool = False) -> Dict[str, Any]:
    """Grant android.permission.CHANGE_CONFIGURATION to a user-chosen localization app via ADB."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate

    ok, pkg = validate_package_name(package_name)
    if not ok:
        return make_response(False, error=pkg)

    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb executable not found in ./tools/platform-tools/ or PATH.")

    return run_sync([adb, "shell", "pm", "grant", pkg, "android.permission.CHANGE_CONFIGURATION"], timeout=25)


def adb_enable_tcpip(port: int = 5555) -> Dict[str, Any]:
    """Enable standard Wireless ADB debugging on a validated TCP port (1024-65535)."""
    try:
        p = int(port)
    except (TypeError, ValueError):
        return make_response(False, error="TCP port must be an integer between 1024 and 65535.")
    if not (1024 <= p <= 65535):
        return make_response(False, error="TCP port must be between 1024 and 65535.")

    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb executable not found in ./tools/platform-tools/ or PATH.")
    return run_sync([adb, "tcpip", str(p)], timeout=20)


def adb_connect_wifi(host_port: str) -> Dict[str, Any]:
    """Connect to Wireless ADB on a validated IPv4:port target."""
    raw = (host_port or "").strip()
    if ":" not in raw:
        return make_response(False, error="Enter target as IPv4:PORT (example: 192.168.1.50:5555).")
    host_str, port_str = raw.rsplit(":", 1)
    try:
        ipaddress.IPv4Address(host_str)
        port = int(port_str)
        if not (1024 <= port <= 65535):
            raise ValueError
    except ValueError:
        return make_response(False, error="Invalid IPv4:PORT format (port must be 1024-65535).")

    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb executable not found in ./tools/platform-tools/ or PATH.")
    return run_sync([adb, "connect", f"{host_str}:{port}"], timeout=25)


def adb_pull_apk(package_name: str, ownership_confirmed: bool = False) -> Dict[str, Any]:
    """Back up an installed application's APK from the user's own device into backups/apks/."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate

    ok, pkg = validate_package_name(package_name)
    if not ok:
        return make_response(False, error=pkg)

    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb executable not found in ./tools/platform-tools/ or PATH.")

    path_res = run_sync([adb, "shell", "pm", "path", pkg], timeout=20)
    if not path_res["success"]:
        return path_res
    lines = [ln.strip() for ln in path_res.get("output", "").splitlines() if ln.strip().startswith("package:")]
    if not lines:
        return make_response(False, error=f"Package '{pkg}' not found on connected device.")

    remote_apk = lines[0].split("package:", 1)[1].strip()
    out_dir = BACKUPS_DIR / "apks"
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / f"{pkg}_{time.strftime('%Y%m%d_%H%M%S')}.apk"
    return start_streamed_process([adb, "pull", remote_apk, str(dest)], f"Backup APK ({pkg})", timeout=180)


def adb_display_info() -> Dict[str, Any]:
    """Read Android screen resolution and DPI density (read-only)."""
    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb executable not found in ./tools/platform-tools/ or PATH.")
    r1 = run_sync([adb, "shell", "wm", "size"], timeout=15)
    r2 = run_sync([adb, "shell", "wm", "density"], timeout=15)
    combined = "\n".join(filter(None, [r1.get("output", ""), r2.get("output", "")]))
    return make_response(r1["success"] or r2["success"], output=combined)


def adb_network_info() -> Dict[str, Any]:
    """Read Wi-Fi interface IP and link status (read-only)."""
    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb executable not found in ./tools/platform-tools/ or PATH.")
    return run_sync([adb, "shell", "ip", "-brief", "addr", "show", "wlan0"], timeout=15)


def adb_reboot_safe_mode(ownership_confirmed: bool = False) -> Dict[str, Any]:
    """Reboot user's Android device into official Safe Mode for third-party app troubleshooting."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate
    adb = _adb_bin()
    if not adb:
        return make_response(False, error="adb executable not found in ./tools/platform-tools/ or PATH.")
    run_sync([adb, "shell", "setprop", "persist.sys.safemode", "1"], timeout=15)
    return run_sync([adb, "reboot"], timeout=30)
