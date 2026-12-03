# AK Process Manager v2 — Phase 2

## Scope

This update replaces the previous streamed-process lifecycle in `backend/runner.py` while preserving the public helper signatures used by the chipset modules:

- `run_sync(command, timeout=300, cwd=None)`
- `start_streamed_process(command, stage_title, timeout=300, cwd=None)`
- `stop_active_process()`
- `drain_logs(max_items=100)`

No chipset module command lines or device workflows were intentionally changed.

## Changes

1. A single atomic operation slot is shared by synchronous and streamed subprocess calls.
2. The operation slot is reserved before a worker thread starts, preventing the startup race that previously allowed overlapping operations.
3. Timeout monitoring uses monotonic deadlines and does not depend on receiving stdout lines.
4. Stop requests are cancellation events. The operation remains marked as running/stopping until its process has exited and the direct child has been reaped.
5. Windows processes are started in a new process group; termination attempts a console break and then uses `taskkill /T /F` to clean up the process tree.
6. POSIX processes are started in a new session and their process group is terminated as a unit.
7. Synchronous commands now use the same operation reservation and can be cancelled through the existing stop bridge method.
8. The progress response retains the existing `running`, `percent`, and `stage` fields and adds a machine-readable `status` field.
9. Command input is checked for a non-empty argument list. Commands continue to use argument arrays and do not use `shell=True`.

## Status values

`idle`, `starting`, `running`, `stopping`, `completed`, `failed`, `timed_out`, `stopped`, and `missing_executable` may be reported in the progress payload.

## Verification

Run the regression tests from the project root:

```bash
python -m unittest discover -s tests -v
```

The included tests cover silent streamed timeout, single-operation serialization, streamed cancellation, synchronous output capture, and synchronous timeout.

## Limitations

- This update has been tested in the current Python environment, not on a physical Windows service workstation.
- Windows process-tree termination must still be verified on Windows 10/11 with representative external tools.
- `run_sync` remains synchronous from the caller's perspective, matching the existing API contract.
- Command-line secret redaction, backend-owned destructive-operation approvals, and firmware/partition validation remain separate remediation tasks; this phase does not claim to resolve them.
