"""Environment & open-source tool health checker for Ayoub Service Tool."""

from __future__ import annotations

import importlib.util
from typing import Any, Dict, List

from backend.runner import make_response, resolve_tool


TOOL_SPECS = [
    {"id": "adb", "name": "Android Platform-Tools (adb)", "license": "Apache-2.0", "folders": ["platform-tools", ""], "bins": ["adb.exe", "adb"]},
    {"id": "fastboot", "name": "Android Platform-Tools (fastboot)", "license": "Apache-2.0", "folders": ["platform-tools", ""], "bins": ["fastboot.exe", "fastboot"]},
    {"id": "heimdall", "name": "Heimdall (Samsung)", "license": "MIT", "folders": ["heimdall", ""], "bins": ["heimdall.exe", "heimdall"]},
    {"id": "spd_dump", "name": "spd_dump (Unisoc / SPD)", "license": "GPL", "folders": ["spd_dump", ""], "bins": ["spd_dump.exe", "spd_dump"]},
    {"id": "scrcpy", "name": "scrcpy (Screen Mirror & Record)", "license": "Apache-2.0", "folders": ["scrcpy", ""], "bins": ["scrcpy.exe", "scrcpy"]},
    {"id": "payload_dumper", "name": "payload-dumper-go (OTA Extractor)", "license": "Apache-2.0", "folders": ["payload-dumper-go", ""], "bins": ["payload-dumper-go.exe", "payload-dumper-go"]},
]

PY_PACKAGES = [
    {"id": "mtkclient", "name": "mtkclient (MediaTek CLI)", "license": "GPL-3.0", "module": "mtkclient"},
    {"id": "edl", "name": "edl (Qualcomm EDL CLI)", "license": "GPL-3.0", "module": "edl"},
    {"id": "pyserial", "name": "pyserial (COM Ports)", "license": "BSD-3-Clause", "module": "serial"},
    {"id": "pyusb", "name": "pyusb (Raw USB)", "license": "BSD-3-Clause", "module": "usb"},
]


def check_tools_health() -> Dict[str, Any]:
    """Check presence and resolved paths of bundled or PATH open-source tools."""
    items: List[Dict[str, Any]] = []
    for spec in TOOL_SPECS:
        path = resolve_tool(spec["folders"], spec["bins"])
        items.append(
            {
                "id": spec["id"],
                "name": spec["name"],
                "license": spec["license"],
                "installed": bool(path),
                "location": path or "Not found (place in ./tools/ or PATH)",
            }
        )

    for pkg in PY_PACKAGES:
        found = importlib.util.find_spec(pkg["module"]) is not None
        items.append(
            {
                "id": pkg["id"],
                "name": pkg["name"],
                "license": pkg["license"],
                "installed": found,
                "location": "Python environment" if found else "Not installed (pip)",
            }
        )

    ready_count = sum(1 for i in items if i["installed"])
    return make_response(
        True,
        output=f"Environment check complete: {ready_count}/{len(items)} open-source components available.",
        data={"tools": items, "ready_count": ready_count, "total_count": len(items)},
    )
