"""Real USB, COM, WMI, ADB, and Fastboot port enumeration."""

from __future__ import annotations

import subprocess
import sys
from typing import Any, Dict, List, Optional

try:
    from serial.tools import list_ports
except ImportError:
    list_ports = None

try:
    import usb.core
except ImportError:
    usb = None

try:
    import wmi as wmi_lib
except ImportError:
    wmi_lib = None

from backend.runner import make_response, resolve_tool


def _classify_vid_pid(desc: str, vid: Optional[int], pid: Optional[int]) -> tuple[str, str]:
    d = (desc or "").lower()
    if vid == 0x1782 or "sprd" in d or "unisoc" in d or "spreadtrum" in d:
        return "SPD BSL / VCOM", "Unisoc / Spreadtrum"
    if (vid == 0x05C6 and pid == 0x9008) or "9008" in d or "qdloader" in d:
        return "EDL 9008", "Qualcomm"
    if vid == 0x0E8D or "mediatek" in d or "preloader" in d or "vcom" in d:
        return "BROM / PreLoader", "MediaTek"
    if vid == 0x04E8 or "samsung" in d:
        return "Download / Modem", "Samsung"
    if vid == 0x12D1 or "huawei" in d or "hisilicon" in d:
        return "Huawei USB", "HiSilicon / Kirin"
    return "Serial COM", "Generic USB"


def _query_wmi_pnp_names() -> Dict[str, Dict[str, str]]:
    """Query Windows WMI Win32_PnPEntity for friendly COM/USB names and driver status."""
    mapping: Dict[str, Dict[str, str]] = {}
    if sys.platform != "win32" or wmi_lib is None:
        return mapping
    try:
        conn = wmi_lib.WMI()
        for item in conn.Win32_PnPEntity():
            name = getattr(item, "Name", "") or ""
            if "(COM" in name:
                start = name.rfind("(COM")
                end = name.find(")", start)
                if end != -1:
                    com = name[start + 1 : end]
                    mapping[com] = {
                        "friendly": name,
                        "status": getattr(item, "Status", "OK") or "OK",
                    }
    except Exception:
        pass
    return mapping


def scan_ports() -> Dict[str, Any]:
    """Enumerate Windows COM ports (pyserial + WMI), raw USB devices (pyusb), ADB, and Fastboot."""
    ports: List[Dict[str, str]] = []
    seen_ids = set()
    wmi_map = _query_wmi_pnp_names()

    # 1. Serial / COM Ports
    if list_ports is not None:
        try:
            for p in list_ports.comports():
                vid_pid = f"{p.vid:04X}:{p.pid:04X}" if (p.vid is not None and p.pid is not None) else "N/A"
                wmi_info = wmi_map.get(p.device, {})
                friendly = wmi_info.get("friendly") or p.description or "USB Serial Device"
                mode, chipset = _classify_vid_pid(friendly, p.vid, p.pid)
                ports.append(
                    {
                        "id": p.device,
                        "port": p.device,
                        "device": friendly,
                        "vid_pid": vid_pid,
                        "mode": mode,
                        "chipset": chipset,
                        "status": wmi_info.get("status", "Ready"),
                    }
                )
                seen_ids.add(vid_pid)
        except Exception:
            pass

    # 2. Raw USB Enumeration via pyusb (catches Spreadtrum BSL, EDL, Odin Download without COM)
    if usb is not None:
        try:
            known_vids = {0x1782, 0x05C6, 0x0E8D, 0x04E8, 0x12D1, 0x18D1}
            for dev in usb.core.find(find_all=True):
                if dev.idVendor in known_vids:
                    vid_pid = f"{dev.idVendor:04X}:{dev.idProduct:04X}"
                    if vid_pid in seen_ids:
                        continue
                    mode, chipset = _classify_vid_pid("", dev.idVendor, dev.idProduct)
                    ports.append(
                        {
                            "id": f"USB-{vid_pid}",
                            "port": f"USB ({vid_pid})",
                            "device": f"{chipset} USB Interface",
                            "vid_pid": vid_pid,
                            "mode": mode,
                            "chipset": chipset,
                            "status": "USB Detected",
                        }
                    )
                    seen_ids.add(vid_pid)
        except Exception:
            pass

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if sys.platform == "win32" else 0

    # 3. ADB Devices
    adb = resolve_tool(["platform-tools", ""], ["adb.exe", "adb"])
    if adb:
        try:
            out = subprocess.check_output(
                [adb, "devices", "-l"],
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
                creationflags=creationflags,
            )
            for line in out.splitlines()[1:]:
                line = line.strip()
                if not line:
                    continue
                parts = line.split()
                if len(parts) >= 2:
                    serial_id, state = parts[0], parts[1]
                    model = next((tok.split(":", 1)[1] for tok in parts[2:] if tok.startswith("model:")), serial_id)
                    ports.append(
                        {
                            "id": f"ADB:{serial_id}",
                            "port": f"ADB:{serial_id}",
                            "device": f"Android ({model})",
                            "vid_pid": "ADB-USB",
                            "mode": f"ADB {state}",
                            "chipset": "Android",
                            "status": "Connected" if state == "device" else state,
                        }
                    )
        except Exception:
            pass

    # 4. Fastboot Devices
    fastboot = resolve_tool(["platform-tools", ""], ["fastboot.exe", "fastboot"])
    if fastboot:
        try:
            out = subprocess.check_output(
                [fastboot, "devices"],
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
                creationflags=creationflags,
            )
            for line in out.splitlines():
                line = line.strip()
                if not line:
                    continue
                parts = line.split()
                if len(parts) >= 2:
                    ports.append(
                        {
                            "id": f"FB:{parts[0]}",
                            "port": f"FB:{parts[0]}",
                            "device": f"Fastboot ({parts[0]})",
                            "vid_pid": "FASTBOOT",
                            "mode": "Fastboot",
                            "chipset": "Android",
                            "status": "Ready",
                        }
                    )
        except Exception:
            pass

    return make_response(True, output=f"Found {len(ports)} port(s).", data={"ports": ports})
