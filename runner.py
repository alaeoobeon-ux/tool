"""Shared, serialized process manager for Ayoub Service Tool.

The public helper signatures are intentionally kept compatible with existing
backend modules. All subprocess work (sync and streamed) shares one operation
slot so device commands cannot overlap accidentally.
"""

from __future__ import annotations

import os
import queue
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.security_logging import record_event


APP_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = APP_ROOT / "tools"
CAPTURES_DIR = APP_ROOT / "captures"
BACKUPS_DIR = APP_ROOT / "backups"

_LOG_QUEUE: "queue.Queue[Dict[str, Any]]" = queue.Queue(maxsize=5000)
_ACTIVE_LOCK = threading.RLock()
_ACTIVE_PROC: Optional[subprocess.Popen] = None
_ACTIVE_CANCEL: Optional[threading.Event] = None
_ACTIVE_THREAD: Optional[threading.Thread] = None
_ACTIVE_ID: Optional[str] = None
_ACTIVE_PROGRESS: Dict[str, Any] = {
    "running": False,
    "percent": 0,
    "stage": "Idle",
    "status": "idle",
}


def make_response(
    success: bool,
    output: str = "",
    error: str = "",
    data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Return the uniform JSON response contract for all PyWebView API calls."""
    return {"success": success, "output": output, "error": error, "data": data}


def push_log(level: str, message: str) -> None:
    """Redact, persist, and enqueue a bounded diagnostic/audit log entry."""
    safe_level = str(level).upper()[:12]
    safe_message = record_event(safe_level, message)
    entry = {
        "timestamp": time.strftime("%H:%M:%S"),
        "level": safe_level,
        "message": safe_message,
    }
    # Keep memory bounded if the UI is not polling while a tool is verbose.
    try:
        _LOG_QUEUE.put_nowait(entry)
    except queue.Full:
        try:
            _LOG_QUEUE.get_nowait()
        except queue.Empty:
            pass
        try:
            _LOG_QUEUE.put_nowait(entry)
        except queue.Full:
            pass


def drain_logs(max_items: int = 100) -> Dict[str, Any]:
    """Drain queued log entries and return current background operation progress."""
    entries: List[Dict[str, Any]] = []
    for _ in range(max(0, min(int(max_items), 1000))):
        try:
            entries.append(_LOG_QUEUE.get_nowait())
        except queue.Empty:
            break
    with _ACTIVE_LOCK:
        progress = dict(_ACTIVE_PROGRESS)
    return make_response(True, data={"logs": entries, "progress": progress})


def resolve_tool(subfolders: List[str], names: List[str]) -> Optional[str]:
    """Resolve a bundled executable relative to APP_ROOT, then system PATH."""
    base_candidates = [TOOLS_DIR]
    if getattr(sys, "frozen", False):
        exe_tools = Path(sys.executable).resolve().parent / "tools"
        base_candidates.insert(0, exe_tools)
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            base_candidates.append(Path(meipass) / "tools")

    # Bundled tools are preferred. Reject path components supplied as names and
    # ensure resolved candidates remain inside the expected tools directory.
    for base in base_candidates:
        try:
            base_resolved = base.resolve()
        except OSError:
            continue
        for sub in subfolders:
            if sub and (Path(sub).is_absolute() or ".." in Path(sub).parts):
                continue
            folder = base_resolved / sub if sub else base_resolved
            for name in names:
                if not isinstance(name, str) or Path(name).name != name:
                    continue
                try:
                    candidate = (folder / name).resolve(strict=True)
                    candidate.relative_to(base_resolved)
                    if candidate.is_file():
                        return str(candidate)
                except (OSError, ValueError):
                    continue

    # PATH fallback remains supported for developer-installed tools.
    for name in names:
        if not isinstance(name, str) or Path(name).name != name:
            continue
        found = shutil.which(name)
        if found:
            try:
                resolved = Path(found).resolve(strict=True)
                if resolved.is_file():
                    return str(resolved)
            except OSError:
                continue
    return None


def _win_creationflags() -> int:
    if sys.platform == "win32":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        flags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        return flags
    return 0


def _popen_group_options() -> Dict[str, Any]:
    """Create an isolated process group so descendants can be stopped too."""
    if os.name == "nt":
        return {"creationflags": _win_creationflags()}
    return {"start_new_session": True}


def _reserve_operation(stage: str, status: str = "starting") -> Tuple[bool, Optional[str], Optional[threading.Event]]:
    """Atomically reserve the single device-operation slot."""
    global _ACTIVE_ID, _ACTIVE_CANCEL, _ACTIVE_PROC
    with _ACTIVE_LOCK:
        if _ACTIVE_PROGRESS["running"]:
            return False, None, None
        operation_id = uuid.uuid4().hex
        cancel_event = threading.Event()
        _ACTIVE_ID = operation_id
        _ACTIVE_CANCEL = cancel_event
        _ACTIVE_PROC = None
        _ACTIVE_PROGRESS.update(
            {"running": True, "percent": 0, "stage": stage, "status": status}
        )
        return True, operation_id, cancel_event


def _set_active_process(operation_id: str, proc: subprocess.Popen) -> bool:
    """Publish the child handle only if this operation still owns the slot."""
    global _ACTIVE_PROC
    with _ACTIVE_LOCK:
        if _ACTIVE_ID != operation_id:
            return False
        _ACTIVE_PROC = proc
        _ACTIVE_PROGRESS["status"] = "running"
        return True


def _finish_operation(operation_id: str, status: str, stage: str, percent: int = 0) -> None:
    """Release the operation slot only after its child has been reaped."""
    global _ACTIVE_PROC, _ACTIVE_CANCEL, _ACTIVE_THREAD, _ACTIVE_ID
    with _ACTIVE_LOCK:
        if _ACTIVE_ID != operation_id:
            return
        _ACTIVE_PROGRESS.update(
            {"running": False, "percent": percent, "stage": stage, "status": status}
        )
        _ACTIVE_PROC = None
        _ACTIVE_CANCEL = None
        _ACTIVE_THREAD = None
        _ACTIVE_ID = None


def _terminate_process_tree(proc: subprocess.Popen, grace_seconds: float = 2.0) -> None:
    """Stop a process and its descendants, then wait/reap the direct child."""
    if os.name == "nt":
        # Try a graceful console event first when the child is still alive.
        if proc.poll() is None:
            try:
                proc.send_signal(signal.CTRL_BREAK_EVENT)
                proc.wait(timeout=grace_seconds)
            except Exception:
                pass
        # Run taskkill even if the root exited: descendants may still hold pipes.
        try:
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=max(grace_seconds, 1.0),
                check=False,
                creationflags=_win_creationflags(),
            )
        except Exception:
            if proc.poll() is None:
                try:
                    proc.kill()
                except Exception:
                    pass
    else:
        # The process group can outlive its leader, so signal it even when
        # proc.poll() already reports an exited root process.
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        except Exception:
            if proc.poll() is None:
                try:
                    proc.terminate()
                except Exception:
                    pass
        try:
            proc.wait(timeout=grace_seconds)
        except subprocess.TimeoutExpired:
            pass
        # Ensure descendants in the original group are gone as well.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except Exception:
            if proc.poll() is None:
                try:
                    proc.kill()
                except Exception:
                    pass

    try:
        proc.wait(timeout=max(grace_seconds, 1.0))
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except Exception:
            pass
        try:
            proc.wait(timeout=2.0)
        except Exception:
            pass


def _validate_command(command: List[str]) -> Optional[str]:
    """Validate an argv sequence; shell parsing is deliberately never used."""
    if not isinstance(command, (list, tuple)) or not command or len(command) > 128:
        return "Command must contain between 1 and 128 arguments."
    total_size = 0
    for part in command:
        if not isinstance(part, (str, os.PathLike)):
            return "Command arguments must be strings or paths."
        value = str(part)
        if not value or "\x00" in value:
            return "Command arguments cannot be empty or contain NUL characters."
        if len(value) > 32768:
            return "A command argument exceeds the maximum supported length."
        total_size += len(value)
    if total_size > 128 * 1024:
        return "The command exceeds the maximum supported size."
    return None


def _redact_command(command: List[str]) -> str:
    """Return a log-safe command preview with credential-like values masked."""
    safe = [str(part) for part in command]
    for index, value in enumerate(safe[:-1]):
        lower = value.lower()
        if lower in {"unlock", "--password", "--token", "--code", "--secret"}:
            safe[index + 1] = "[REDACTED]"
        elif lower.startswith(("--password=", "--token=", "--secret=", "--code=")):
            key = value.split("=", 1)[0]
            safe[index] = f"{key}=[REDACTED]"
    return subprocess.list2cmdline(safe) if os.name == "nt" else " ".join(
        subprocess.list2cmdline([item]) for item in safe
    )


def run_sync(
    command: List[str],
    timeout: int = 300,
    cwd: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run a synchronous subprocess with a real deadline and cancellable tree cleanup."""
    global _ACTIVE_PROC
    validation_error = _validate_command(command)
    if validation_error:
        return make_response(False, error=validation_error)
    try:
        timeout = min(3600, max(1, int(timeout)))
    except (TypeError, ValueError, OverflowError):
        return make_response(False, error="Timeout must be a valid integer between 1 and 3600 seconds.")
    cmd = [str(part) for part in command]
    stage = Path(cmd[0]).name or "Command"
    reserved, operation_id, cancel_event = _reserve_operation(stage, "starting")
    if not reserved or operation_id is None or cancel_event is None:
        return make_response(False, error="Another operation is already running. Stop it first.")

    push_log("CMD", _redact_command(cmd))
    proc: Optional[subprocess.Popen] = None
    outcome_status = "failed"
    outcome_stage = f"{stage} — Failed"
    outcome_percent = 0
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(cwd) if cwd else None,
            shell=False,
            **_popen_group_options(),
        )
        _set_active_process(operation_id, proc)
        if cancel_event.is_set():
            _terminate_process_tree(proc)
            stdout, stderr = proc.communicate()
            msg = "Operation stopped by user."
            outcome_status, outcome_stage = "stopped", f"{stage} — Stopped"
            push_log("WARN", msg)
            return make_response(False, output=(stdout or "").strip(), error=msg)

        deadline = time.monotonic() + timeout
        timed_out = False
        stopped = False
        while True:
            if cancel_event.is_set():
                stopped = True
                _terminate_process_tree(proc)
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                timed_out = True
                _terminate_process_tree(proc)
                break
            try:
                stdout, stderr = proc.communicate(timeout=min(0.2, remaining))
                break
            except subprocess.TimeoutExpired:
                continue

        if proc.poll() is None:
            _terminate_process_tree(proc)
        stdout, stderr = proc.communicate()
        stdout = (stdout or "").replace("\r\n", "\n").replace("\r", "\n").strip()
        stderr = (stderr or "").replace("\r\n", "\n").replace("\r", "\n").strip()
        for line in stdout.splitlines():
            if line.strip():
                push_log("INFO", line.strip())
        if stderr:
            level = "ERR" if proc.returncode != 0 else "WARN"
            for line in stderr.splitlines():
                if line.strip():
                    push_log(level, line.strip())

        if stopped:
            msg = "Operation stopped by user."
            outcome_status, outcome_stage = "stopped", f"{stage} — Stopped"
            push_log("WARN", msg)
            return make_response(False, output=stdout, error=msg, data={"returncode": proc.returncode})
        if timed_out:
            msg = f"Command timed out after {timeout} seconds."
            outcome_status, outcome_stage = "timed_out", f"{stage} — Timed Out"
            push_log("ERR", msg)
            return make_response(False, output=stdout, error=msg, data={"returncode": proc.returncode, "timed_out": True})
        if proc.returncode == 0:
            outcome_status, outcome_stage, outcome_percent = "completed", f"{stage} — Completed", 100
            return make_response(True, output=stdout, error=stderr, data={"returncode": 0})
        return make_response(
            False,
            output=stdout,
            error=stderr or f"Command exited with code {proc.returncode}.",
            data={"returncode": proc.returncode},
        )
    except FileNotFoundError:
        outcome_status, outcome_stage = "missing_executable", "Missing executable"
        msg = f"Executable not found: {cmd[0]}"
        push_log("ERR", msg)
        return make_response(False, error=msg)
    except Exception as exc:
        outcome_status, outcome_stage = "failed", f"{stage} — Error"
        msg = f"Unexpected execution error: {exc}"
        push_log("ERR", msg)
        return make_response(False, error=msg)
    finally:
        if proc is not None and proc.poll() is None:
            _terminate_process_tree(proc)
        _finish_operation(operation_id, outcome_status, outcome_stage, outcome_percent)


def start_streamed_process(
    command: List[str],
    stage_title: str,
    timeout: int = 300,
    cwd: Optional[Path] = None,
) -> Dict[str, Any]:
    """Launch one streamed operation; monitor output, timeout and cancellation independently."""
    global _ACTIVE_THREAD
    validation_error = _validate_command(command)
    if validation_error:
        return make_response(False, error=validation_error)
    try:
        timeout = min(3600, max(1, int(timeout)))
    except (TypeError, ValueError, OverflowError):
        return make_response(False, error="Timeout must be a valid integer between 1 and 3600 seconds.")
    cmd = [str(part) for part in command]
    reserved, operation_id, cancel_event = _reserve_operation(stage_title, "starting")
    if not reserved or operation_id is None or cancel_event is None:
        return make_response(False, error="Another operation is already running. Stop it first.")

    def _worker() -> None:
        proc: Optional[subprocess.Popen] = None
        reader: Optional[threading.Thread] = None
        output_queue: "queue.Queue[Optional[str]]" = queue.Queue()
        start_ts = time.monotonic()
        step = 5
        final_status = "failed"
        final_stage = f"{stage_title} — Failed"
        final_percent = 0
        try:
            if cancel_event.is_set():
                final_status = "stopped"
                final_stage = f"{stage_title} — Stopped"
                return

            push_log("CMD", _redact_command(cmd))
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=str(cwd) if cwd else None,
                bufsize=1,
                shell=False,
                **_popen_group_options(),
            )
            _set_active_process(operation_id, proc)
            if cancel_event.is_set():
                _terminate_process_tree(proc)

            def _read_output() -> None:
                try:
                    assert proc is not None and proc.stdout is not None
                    for line in proc.stdout:
                        output_queue.put(line)
                finally:
                    output_queue.put(None)

            reader = threading.Thread(target=_read_output, name=f"AKOutput-{operation_id[:8]}", daemon=True)
            reader.start()
            deadline = start_ts + timeout
            stream_finished = False
            timed_out = False
            stopped = False

            while not stream_finished:
                if cancel_event.is_set():
                    stopped = True
                    _terminate_process_tree(proc)
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    timed_out = True
                    _terminate_process_tree(proc)
                    break
                try:
                    item = output_queue.get(timeout=min(0.15, remaining))
                except queue.Empty:
                    # A process can exit without producing another line.
                    if proc.poll() is not None:
                        # The root may have exited while a descendant still
                        # owns the inherited stdout handle. Clean the group.
                        _terminate_process_tree(proc)
                        try:
                            item = output_queue.get_nowait()
                        except queue.Empty:
                            break
                    else:
                        continue
                if item is None:
                    stream_finished = True
                    break
                line = item.replace("\r", "").strip()
                if line:
                    lower = line.lower()
                    level = "ERR" if any(token in lower for token in ("error", "failed", "cannot", "exception")) else "INFO"
                    push_log(level, line)
                    step = min(94, step + 3)
                    with _ACTIVE_LOCK:
                        if _ACTIVE_ID == operation_id:
                            _ACTIVE_PROGRESS["percent"] = step

            if timed_out or stopped:
                _terminate_process_tree(proc)
            else:
                # Wait is bounded by the same operation deadline.
                remaining = max(0.0, deadline - time.monotonic())
                try:
                    proc.wait(timeout=remaining)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    _terminate_process_tree(proc)

            return_code = proc.poll()
            if stopped:
                final_status = "stopped"
                final_stage = f"{stage_title} — Stopped"
                push_log("WARN", f"{stage_title} stopped by user.")
            elif timed_out:
                final_status = "timed_out"
                final_stage = f"{stage_title} — Timed Out"
                push_log("ERR", f"{stage_title} timed out after {timeout}s.")
            elif return_code == 0:
                final_status = "completed"
                final_stage = f"{stage_title} — Completed"
                final_percent = 100
                push_log("OK", f"{stage_title} completed successfully.")
            else:
                final_status = "failed"
                final_stage = f"{stage_title} — Failed (code {return_code})"
                push_log("ERR", f"{stage_title} exited with status code {return_code}.")
        except FileNotFoundError:
            push_log("ERR", f"Executable not found: {cmd[0]}")
            final_status = "missing_executable"
            final_stage = "Missing executable"
        except Exception as exc:
            push_log("ERR", f"{stage_title} error: {exc}")
            final_status = "failed"
            final_stage = f"{stage_title} — Error"
        finally:
            if proc is not None and proc.poll() is None:
                _terminate_process_tree(proc)
            if proc is not None and proc.stdout is not None:
                try:
                    proc.stdout.close()
                except Exception:
                    pass
            if reader is not None and reader.is_alive():
                reader.join(timeout=1.0)
            _finish_operation(operation_id, final_status, final_stage, final_percent)

    thread = threading.Thread(target=_worker, name=f"AKProcess-{operation_id[:8]}", daemon=True)
    with _ACTIVE_LOCK:
        if _ACTIVE_ID != operation_id:
            return make_response(False, error="Operation reservation was lost.")
        _ACTIVE_THREAD = thread
    try:
        thread.start()
    except Exception as exc:
        _finish_operation(operation_id, "failed", f"{stage_title} — Could not start", 0)
        return make_response(False, error=f"Could not start operation thread: {exc}")
    return make_response(True, output=f"Started: {stage_title}", data={"stage": stage_title, "operation_id": operation_id})


def stop_active_process() -> Dict[str, Any]:
    """Request cancellation; the worker owns termination and slot release."""
    with _ACTIVE_LOCK:
        if not _ACTIVE_PROGRESS["running"] or _ACTIVE_CANCEL is None:
            return make_response(True, output="No active operation to stop.")
        _ACTIVE_CANCEL.set()
        _ACTIVE_PROGRESS["status"] = "stopping"
        _ACTIVE_PROGRESS["stage"] = f"{_ACTIVE_PROGRESS.get('stage', 'Operation')} — Stopping"
    push_log("WARN", "Stop requested. Waiting for the active process tree to exit...")
    return make_response(True, output="Stop requested. The operation will be marked stopped after its process exits.")
