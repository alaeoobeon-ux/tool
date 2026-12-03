"""MediaTek GPT inspection, partition backup, and stock image flashing via mtkclient."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Dict

from backend.legal_gate import require_legal_and_ownership
from backend.input_security import validate_partition_name, validate_existing_file, validate_optional_file
from backend.device_safety import inspect_firmware_file
from backend.runner import BACKUPS_DIR, make_response, start_streamed_process


def _mtk_base_cmd(da_path: str = "") -> list[str]:
    cmd = [sys.executable, "-m", "mtkclient"]
    if da_path.strip():
        cmd.extend(["--loader", da_path.strip()])
    return cmd


def mtk_read_info(da_path: str = "") -> Dict[str, Any]:
    """Read MediaTek GPT partition table (read-only) using mtkclient printgpt."""
    valid_da, da = validate_optional_file(da_path, label="Download Agent", extensions={".bin", ".da"})
    if not valid_da:
        return make_response(False, error=da)
    cmd = _mtk_base_cmd(da) + ["printgpt"]
    return start_streamed_process(cmd, "MediaTek Read GPT", timeout=300)


def mtk_backup(
    partition: str,
    da_path: str = "",
    ownership_confirmed: bool = False,
    expected_sha256: str = "",
) -> Dict[str, Any]:
    """Backup a single partition from the user's own MediaTek device."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate

    valid_part, part = validate_partition_name(partition)
    if not valid_part:
        return make_response(False, error=part)
    valid_da, da = validate_optional_file(da_path, label="Download Agent", extensions={".bin", ".da"})
    if not valid_da:
        return make_response(False, error=da)

    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    out_file = BACKUPS_DIR / f"mtk_{part}_{time.strftime('%Y%m%d_%H%M%S')}.img"
    cmd = _mtk_base_cmd(da) + ["r", part, str(out_file)]
    return start_streamed_process(cmd, f"MediaTek Backup ({part})", timeout=300)


def mtk_flash(
    partition: str,
    image_path: str,
    da_path: str = "",
    ownership_confirmed: bool = False,
    expected_sha256: str = "",
) -> Dict[str, Any]:
    """Write an official stock image to a MediaTek partition via mtkclient."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate

    valid_part, part = validate_partition_name(partition)
    if not valid_part:
        return make_response(False, error=part)
    valid_img, img, image_report = inspect_firmware_file(image_path, label="Firmware image", extensions={".img"}, expected_sha256=expected_sha256)
    if not valid_img:
        return make_response(False, error=img)
    valid_da, da = validate_optional_file(da_path, label="Download Agent", extensions={".bin", ".da"})
    if not valid_da:
        return make_response(False, error=da)

    from backend.runner import push_log
    push_log("INFO", f"Firmware preflight passed: {image_report['size_bytes']} bytes; SHA-256 {image_report['sha256']}")
    push_log("WARN", "Firmware/device compatibility has not been independently verified by AK Service Tool.")
    cmd = _mtk_base_cmd(da) + ["w", part, img]
    return start_streamed_process(cmd, f"MediaTek Stock Flash ({part})", timeout=300)
