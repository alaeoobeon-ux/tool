"""Qualcomm EDL 9008 GPT reading, partition backup, and official QFIL stock flashing via edl."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Dict

from backend.legal_gate import require_legal_and_ownership
from backend.input_security import validate_partition_name, validate_existing_file, validate_optional_file
from backend.device_safety import validate_qfil_xml
from backend.runner import BACKUPS_DIR, make_response, start_streamed_process


def _edl_base_cmd(memory: str, loader_path: str) -> list[str]:
    mem = memory.lower().strip() if isinstance(memory, str) else ""
    cmd = [sys.executable, "-m", "edl", f"--memory={mem}"]
    if loader_path.strip():
        cmd.append(f"--loader={loader_path.strip()}")
    return cmd


def qc_read_gpt(memory: str = "ufs", loader_path: str = "") -> Dict[str, Any]:
    """Read Qualcomm GPT partition table via Firehose loader (read-only)."""
    if (not isinstance(memory, str) or memory.lower().strip() not in {"ufs", "emmc"}):
        return make_response(False, error="Memory type must be UFS or eMMC.")
    valid_loader, loader = validate_optional_file(loader_path, label="Firehose loader", extensions={".elf", ".mbn", ".bin"})
    if not valid_loader:
        return make_response(False, error=loader)
    cmd = _edl_base_cmd(memory, loader) + ["printgpt"]
    return start_streamed_process(cmd, "Qualcomm EDL Read GPT", timeout=300)


def qc_backup(
    partition: str,
    memory: str = "ufs",
    loader_path: str = "",
    ownership_confirmed: bool = False,
) -> Dict[str, Any]:
    """Backup a single partition from the user's own Qualcomm device in EDL 9008 mode."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate

    if (not isinstance(memory, str) or memory.lower().strip() not in {"ufs", "emmc"}):
        return make_response(False, error="Memory type must be UFS or eMMC.")
    valid_part, part = validate_partition_name(partition)
    if not valid_part:
        return make_response(False, error=part)
    valid_loader, loader = validate_optional_file(loader_path, label="Firehose loader", extensions={".elf", ".mbn", ".bin"})
    if not valid_loader:
        return make_response(False, error=loader)

    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    out_file = BACKUPS_DIR / f"qc_{part}_{time.strftime('%Y%m%d_%H%M%S')}.img"
    cmd = _edl_base_cmd(memory, loader) + ["r", part, str(out_file)]
    return start_streamed_process(cmd, f"Qualcomm Backup ({part})", timeout=300)


def qc_flash(
    rawprogram_xml: str,
    patch_xml: str,
    memory: str = "ufs",
    loader_path: str = "",
    ownership_confirmed: bool = False,
) -> Dict[str, Any]:
    """Flash official OEM QFIL XML firmware via edl."""
    gate = require_legal_and_ownership(ownership_confirmed)
    if gate:
        return gate

    if (not isinstance(memory, str) or memory.lower().strip() not in {"ufs", "emmc"}):
        return make_response(False, error="Memory type must be UFS or eMMC.")
    valid_raw, raw_value = validate_qfil_xml(rawprogram_xml, label="Rawprogram XML")
    valid_patch, patch_value = validate_qfil_xml(patch_xml, label="Patch XML")
    valid_loader, loader = validate_optional_file(loader_path, label="Firehose loader", extensions={".elf", ".mbn", ".bin"})
    if not valid_raw:
        return make_response(False, error=raw_value)
    if not valid_patch:
        return make_response(False, error=patch_value)
    if not valid_loader:
        return make_response(False, error=loader)
    raw_p, patch_p = Path(raw_value), Path(patch_value)
    cmd = _edl_base_cmd(memory, loader) + ["qfil", str(raw_p), str(patch_p), str(raw_p.parent)]
    return start_streamed_process(cmd, "Qualcomm QFIL Stock Flash", timeout=300)
