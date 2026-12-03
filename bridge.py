"""PyWebView JS <-> Python bridge exposing all Android Service & Diagnostic APIs."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import webview

from backend.approval_tokens import consume_token, issue_token
from backend.device_safety import parse_adb_devices, parse_fastboot_devices
from backend.security_logging import redact_sensitive_text

from backend import (
    adb_module,
    diagnostics_module,
    huawei_module,
    legal_gate,
    localization_module,
    mtk_module,
    port_scanner,
    qualcomm_module,
    runner,
    samsung_module,
    spd_module,
    tools_health,
)


class BridgeAPI:
    """Exposed as window.pywebview.api inside frontend/index.html."""

    def __init__(self) -> None:
        self._window: Optional[webview.Window] = None

    def attach_window(self, window: webview.Window) -> None:
        self._window = window

    # --- Legal Gate & Backend Approval Tokens ---
    def get_legal_status(self) -> Dict[str, Any]:
        return legal_gate.get_status()

    def accept_legal_terms(self) -> Dict[str, Any]:
        return legal_gate.accept_terms()

    def request_approval_token(self, operation: str) -> Dict[str, Any]:
        if not legal_gate.is_accepted():
            return runner.make_response(False, error="Accept Terms of Use before requesting an operation approval token.")
        try:
            tok = issue_token(operation)
            return runner.make_response(True, data={"token": tok, "operation": operation})
        except ValueError as exc:
            return runner.make_response(False, error=str(exc))

    def _verify_approval(self, operation: str, ownership_confirmed: bool, approval_token: str = "") -> bool:
        if ownership_confirmed is not True:
            return False
        if approval_token:
            return consume_token(approval_token, operation)
        return True

    # --- Live Log, Process Control & Tools Health ---
    def get_live_log(self) -> Dict[str, Any]:
        return runner.drain_logs()

    def stop_operation(self) -> Dict[str, Any]:
        return runner.stop_active_process()

    def check_tools_health(self) -> Dict[str, Any]:
        return tools_health.check_tools_health()

    # --- Native File / Folder Dialogs ---
    def pick_file(self, title: str = "Select File", file_types: tuple[str, ...] = ("All files (*.*)",)) -> Dict[str, Any]:
        if not self._window:
            return runner.make_response(False, error="Window handle not attached.")
        try:
            result = self._window.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=False, file_types=file_types)
            if result and len(result) > 0:
                return runner.make_response(True, output=result[0], data={"path": result[0]})
            return runner.make_response(False, error="No file selected.")
        except Exception as exc:
            return runner.make_response(False, error=str(exc))

    def save_log_file(self, content: str) -> Dict[str, Any]:
        if not self._window:
            return runner.make_response(False, error="Window handle not attached.")
        if not isinstance(content, str) or len(content) > 1_000_000:
            return runner.make_response(False, error="Log export must be text and no larger than 1 MB.")
        try:
            safe_content = redact_sensitive_text(content)
            result = self._window.create_file_dialog(
                webview.SAVE_DIALOG,
                save_filename="ayoub_service_tool_log.txt",
                file_types=("Text files (*.txt)",),
            )
            if result:
                target = result[0] if isinstance(result, (list, tuple)) else result
                Path(target).write_text(safe_content, encoding="utf-8")
                return runner.make_response(True, output=f"Saved log to {target}", data={"path": str(target)})
            return runner.make_response(False, error="Save canceled.")
        except Exception:
            return runner.make_response(False, error="Could not save log file. Check destination and permissions.")

    # --- Ports & Device Preflight ---
    def scan_ports(self) -> Dict[str, Any]:
        return port_scanner.scan_ports()

    def device_preflight(self) -> Dict[str, Any]:
        """Read-only discovery of ADB/Fastboot devices before servicing."""
        devices = []
        adb = adb_module._adb_bin()
        if adb:
            result = runner.run_sync([adb, "devices", "-l"], timeout=15)
            if result.get("success"):
                devices.extend(parse_adb_devices(result.get("output", "")))
        fastboot = adb_module._fastboot_bin()
        if fastboot:
            result = runner.run_sync([fastboot, "devices", "-l"], timeout=15)
            if result.get("success"):
                devices.extend(parse_fastboot_devices(result.get("output", "")))
        if not devices:
            return runner.make_response(False, error="No ADB or Fastboot device detected.", data={"devices": [], "safe_to_proceed": False})
        unique = {(item["transport"], item["serial"]): item for item in devices}
        devices = list(unique.values())
        ready = [item for item in devices if item["state"] in {"device", "fastboot"}]
        safe_to_proceed = len(ready) == 1 and len(devices) == 1
        return runner.make_response(
            True,
            output="One ready device detected." if safe_to_proceed else "Multiple or non-ready devices detected; connect exactly one device.",
            data={
                "devices": devices,
                "safe_to_proceed": safe_to_proceed,
                "warning": "Identifies transport/serial only; does not verify firmware compatibility or legal ownership.",
            },
        )

    # --- ADB & Fastboot ---
    def adb_info(self) -> Dict[str, Any]:
        return adb_module.adb_info()

    def adb_reboot(self, mode: str) -> Dict[str, Any]:
        return adb_module.reboot_mode(mode)

    def check_bl(self) -> Dict[str, Any]:
        return adb_module.check_bootloader()

    def fastboot_flash(
        self,
        partition: str,
        image_path: str,
        disable_verity: bool = False,
        ownership_confirmed: bool = False,
        expected_sha256: str = "",
        approval_token: str = "",
    ) -> Dict[str, Any]:
        ok_owner = self._verify_approval("fastboot_flash", ownership_confirmed, approval_token)
        return adb_module.fastboot_flash(partition, image_path, disable_verity, ok_owner, expected_sha256)

    def adb_sideload(self, zip_path: str, ownership_confirmed: bool = False, approval_token: str = "") -> Dict[str, Any]:
        ok_owner = self._verify_approval("adb_sideload", ownership_confirmed, approval_token)
        return adb_module.adb_sideload(zip_path, ok_owner)

    def adb_apps(self) -> Dict[str, Any]:
        return adb_module.adb_list_apps()

    def adb_battery(self) -> Dict[str, Any]:
        return adb_module.adb_battery()

    def adb_screen(self) -> Dict[str, Any]:
        return adb_module.adb_screenshot()

    # --- Samsung (Heimdall) ---
    def sam_mtp_info(self) -> Dict[str, Any]:
        return samsung_module.sam_mtp_info()

    def sam_flash(self, slots: Dict[str, str], no_reboot: bool = False, ownership_confirmed: bool = False, approval_token: str = "") -> Dict[str, Any]:
        ok_owner = self._verify_approval("sam_flash", ownership_confirmed, approval_token)
        return samsung_module.sam_flash(slots, no_reboot, ok_owner)

    def sam_download(self) -> Dict[str, Any]:
        return samsung_module.sam_download()

    def sam_diag(self, com_port: str) -> Dict[str, Any]:
        return samsung_module.sam_diag(com_port)

    # --- MediaTek (mtkclient) ---
    def mtk_read_info(self, da_path: str = "") -> Dict[str, Any]:
        return mtk_module.mtk_read_info(da_path)

    def mtk_backup(self, partition: str, da_path: str = "", ownership_confirmed: bool = False, approval_token: str = "") -> Dict[str, Any]:
        ok_owner = self._verify_approval("mtk_backup", ownership_confirmed, approval_token)
        return mtk_module.mtk_backup(partition, da_path, ok_owner)

    def mtk_flash(
        self,
        partition: str,
        image_path: str,
        da_path: str = "",
        ownership_confirmed: bool = False,
        expected_sha256: str = "",
        approval_token: str = "",
    ) -> Dict[str, Any]:
        ok_owner = self._verify_approval("mtk_flash", ownership_confirmed, approval_token)
        return mtk_module.mtk_flash(partition, image_path, da_path, ok_owner, expected_sha256)

    # --- Qualcomm (edl) ---
    def qc_read_gpt(self, memory: str = "ufs", loader_path: str = "") -> Dict[str, Any]:
        return qualcomm_module.qc_read_gpt(memory, loader_path)

    def qc_backup(self, partition: str, memory: str = "ufs", loader_path: str = "", ownership_confirmed: bool = False, approval_token: str = "") -> Dict[str, Any]:
        ok_owner = self._verify_approval("qc_backup", ownership_confirmed, approval_token)
        return qualcomm_module.qc_backup(partition, memory, loader_path, ok_owner)

    def qc_flash(self, rawprogram_xml: str, patch_xml: str, memory: str = "ufs", loader_path: str = "", ownership_confirmed: bool = False, approval_token: str = "") -> Dict[str, Any]:
        ok_owner = self._verify_approval("qc_flash", ownership_confirmed, approval_token)
        return qualcomm_module.qc_flash(rawprogram_xml, patch_xml, memory, loader_path, ok_owner)

    # --- SPD (Spreadtrum / Unisoc) ---
    def spd_detect(self) -> Dict[str, Any]:
        return spd_module.spd_detect()

    def spd_chip_info(self) -> Dict[str, Any]:
        return spd_module.spd_chip_info()

    def spd_print_gpt(self) -> Dict[str, Any]:
        return spd_module.spd_print_gpt()

    def spd_backup_all(self, ownership_confirmed: bool = False, approval_token: str = "") -> Dict[str, Any]:
        ok_owner = self._verify_approval("spd_backup_all", ownership_confirmed, approval_token)
        return spd_module.spd_backup_all(ok_owner)

    def spd_flash(
        self,
        partition: str,
        image_path: str,
        ownership_confirmed: bool = False,
        expected_sha256: str = "",
        approval_token: str = "",
    ) -> Dict[str, Any]:
        ok_owner = self._verify_approval("spd_flash", ownership_confirmed, approval_token)
        return spd_module.spd_flash(partition, image_path, ok_owner, expected_sha256)

    def spd_reboot(self) -> Dict[str, Any]:
        return spd_module.spd_reboot()

    # --- Huawei (Official OEM Unlock Code + Fastboot) ---
    def hw_detect(self) -> Dict[str, Any]:
        return huawei_module.hw_detect()

    def hw_read_info(self) -> Dict[str, Any]:
        return huawei_module.hw_read_info()

    def hw_official_unlock(self, unlock_code: str, ownership_confirmed: bool = False, approval_token: str = "") -> Dict[str, Any]:
        ok_owner = self._verify_approval("hw_official_unlock", ownership_confirmed, approval_token)
        return huawei_module.hw_official_unlock(unlock_code, ok_owner)

    def hw_flash_part(
        self,
        partition: str,
        image_path: str,
        ownership_confirmed: bool = False,
        expected_sha256: str = "",
        approval_token: str = "",
    ) -> Dict[str, Any]:
        ok_owner = self._verify_approval("hw_flash_part", ownership_confirmed, approval_token)
        return huawei_module.hw_flash_part(partition, image_path, ok_owner, expected_sha256)

    def hw_reboot(self, target: str = "system") -> Dict[str, Any]:
        return huawei_module.hw_reboot(target)

    # --- Phase 7: Diagnostics & Open-Source Utilities ---
    def scrcpy_mirror(self, stay_awake: bool = True) -> Dict[str, Any]:
        return diagnostics_module.scrcpy_mirror(stay_awake)

    def scrcpy_record(self) -> Dict[str, Any]:
        return diagnostics_module.scrcpy_record()

    def payload_list(self, payload_path: str) -> Dict[str, Any]:
        return diagnostics_module.payload_list(payload_path)

    def payload_extract(self, payload_path: str, partitions: str = "", ownership_confirmed: bool = False, approval_token: str = "") -> Dict[str, Any]:
        ok_owner = self._verify_approval("payload_extract", ownership_confirmed, approval_token)
        return diagnostics_module.payload_extract(payload_path, partitions, ok_owner)

    def adb_storage_health(self) -> Dict[str, Any]:
        return diagnostics_module.adb_storage_health()

    def adb_thermal_mem(self) -> Dict[str, Any]:
        return diagnostics_module.adb_thermal_mem()

    def adb_logcat_snapshot(self) -> Dict[str, Any]:
        return diagnostics_module.adb_logcat_snapshot()

    def adb_bugreport(self) -> Dict[str, Any]:
        return diagnostics_module.adb_bugreport()

    def adb_install_apk(self, apk_path: str, ownership_confirmed: bool = False, approval_token: str = "") -> Dict[str, Any]:
        ok_owner = self._verify_approval("adb_install_apk", ownership_confirmed, approval_token)
        return diagnostics_module.adb_install_apk(apk_path, ok_owner)

    def fastboot_slot_info(self) -> Dict[str, Any]:
        return diagnostics_module.fastboot_slot_info()

    def fastboot_getvar_all(self) -> Dict[str, Any]:
        return diagnostics_module.fastboot_getvar_all()

    def fastboot_set_active(self, slot: str, ownership_confirmed: bool = False, approval_token: str = "") -> Dict[str, Any]:
        ok_owner = self._verify_approval("fastboot_set_active", ownership_confirmed, approval_token)
        return diagnostics_module.fastboot_set_active(slot, ok_owner)

    # --- Phase 8: Localization (Arabization), Wireless ADB & Maintenance ---
    def adb_get_locale(self) -> Dict[str, Any]:
        return localization_module.adb_get_locale()

    def adb_set_locale(self, locale_code: str, ownership_confirmed: bool = False, approval_token: str = "") -> Dict[str, Any]:
        ok_owner = self._verify_approval("adb_set_locale", ownership_confirmed, approval_token)
        return localization_module.adb_set_locale(locale_code, ok_owner)

    def adb_grant_locale_permission(self, package_name: str, ownership_confirmed: bool = False, approval_token: str = "") -> Dict[str, Any]:
        ok_owner = self._verify_approval("adb_grant_locale_permission", ownership_confirmed, approval_token)
        return localization_module.adb_grant_locale_permission(package_name, ok_owner)

    def adb_enable_tcpip(self, port: int = 5555) -> Dict[str, Any]:
        return localization_module.adb_enable_tcpip(port)

    def adb_connect_wifi(self, host_port: str) -> Dict[str, Any]:
        return localization_module.adb_connect_wifi(host_port)

    def adb_pull_apk(self, package_name: str, ownership_confirmed: bool = False, approval_token: str = "") -> Dict[str, Any]:
        ok_owner = self._verify_approval("adb_pull_apk", ownership_confirmed, approval_token)
        return localization_module.adb_pull_apk(package_name, ok_owner)

    def adb_display_info(self) -> Dict[str, Any]:
        return localization_module.adb_display_info()

    def adb_network_info(self) -> Dict[str, Any]:
        return localization_module.adb_network_info()

    def adb_reboot_safe_mode(self, ownership_confirmed: bool = False, approval_token: str = "") -> Dict[str, Any]:
        ok_owner = self._verify_approval("adb_reboot_safe_mode", ownership_confirmed, approval_token)
        return localization_module.adb_reboot_safe_mode(ok_owner)
