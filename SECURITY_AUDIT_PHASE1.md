# Ayoub Service Tool — Security Audit (Phase 1)

**Project direction:** Professional service utility  
**UI language target:** English  
**Audit date:** 2026-12-02  
**Scope:** Static review of the supplied ZIP source (`main.py`, `backend/*.py`, `frontend/index.html`, packaging files and dependencies).

## Executive summary

The project has a useful modular foundation, and Python source compilation passed. However, the current build should be treated as a **development prototype, not a production-ready service tool**. The most important risks are the privileged JavaScript-to-Python bridge combined with a remotely loaded JavaScript dependency, unsafe HTML construction from USB/device metadata, and operation approvals that are represented by caller-supplied booleans rather than backend-owned authorization state.

No code changes were made during this audit phase. This document records findings and the recommended remediation order so the next phase can make controlled changes without silently changing existing device workflows.

## Findings

### F-01 — Remote JavaScript executes in a privileged desktop UI

- **Severity:** Critical
- **Files:** `frontend/index.html` (external Tailwind CDN script near the document head); `main.py` (PyWebView window exposes `BridgeAPI` through `js_api`).
- **Evidence:** The UI loads `https://cdn.tailwindcss.com/3.4.17` as a script while the page also has access to `window.pywebview.api`.
- **Risk:** A compromise, malicious update, or supply-chain incident affecting that remote script could execute JavaScript in the application page and invoke the exposed Python bridge. That bridge includes device operations and native file-dialog methods.
- **Recommendation:** Remove runtime CDN JavaScript. Bundle all required CSS/assets locally, pin and verify build dependencies, and add a restrictive Content Security Policy compatible with the local app. Keep the bridge surface minimal and validate every operation in Python.

### F-02 — USB/COM metadata is inserted into HTML without escaping

- **Severity:** High
- **Files:** `frontend/index.html` (`renderPorts`, especially the template assigned to `tbody.innerHTML`); `backend/port_scanner.py` (device names and descriptions originate from WMI, serial descriptors and USB metadata).
- **Evidence:** `p.port`, `p.device`, `p.vid_pid`, `p.mode`, and `p.status` are interpolated directly into an HTML string.
- **Risk:** Device metadata is external input. A crafted or malformed device descriptor/name could be interpreted as markup or script by the WebView. In this application, script execution is especially serious because the Python bridge is exposed.
- **Recommendation:** Build table rows and cells with DOM APIs and assign all external values using `textContent`. Do not interpolate device-derived values into `innerHTML`. Keep `innerHTML` only for constant, developer-authored markup.

### F-03 — Destructive-operation approval is controlled by a JavaScript boolean

- **Severity:** High
- **Files:** `backend/bridge.py` (flash/backup methods accept `ownership_confirmed`); `backend/legal_gate.py` (`require_legal_and_ownership`); all device modules that call the gate; `frontend/index.html` (UI sends `true`).
- **Evidence:** The backend trusts a caller-supplied boolean. A direct bridge/API invocation can pass `True` without using the visible ownership modal. Legal acceptance is also exposed as a bridge method and stored as a plain local text file.
- **Risk:** The modal is a user-experience safeguard, not an authorization boundary. The current boolean does not prove that the user approved the exact device, files, partition, and operation being executed. The local terms file can also be modified by a user with access to the profile.
- **Recommendation:** Replace boolean trust with backend-owned, short-lived, single-use approvals bound to a canonical operation description and its arguments. Present the final approval through a trusted native confirmation surface where feasible. Re-check the approval immediately before process launch. Treat terms acceptance as a legal acknowledgement, not as a security control.

### F-04 — Sensitive command arguments are written to the live log

- **Severity:** High
- **Files:** `backend/runner.py` (`run_sync` logs the full command); `backend/huawei_module.py` (`hw_official_unlock` passes a user-entered unlock code to `run_sync`).
- **Evidence:** `run_sync` formats and logs every argument in the command line. The Huawei unlock path includes a user-provided code in that argument list.
- **Risk:** A sensitive value can appear in the on-screen console and in any log the user copies or exports. Other future tools may introduce additional secrets.
- **Recommendation:** Add structured command logging with explicit redaction metadata. Never log secret values, authentication codes, tokens, or private keys. Review child-process output before logging it as well.

### F-05 — Streamed-process timeout and stop handling have race conditions

- **Severity:** High
- **Files:** `backend/runner.py` (`start_streamed_process`, worker thread, `stop_active_process`).
- **Evidence:** The timeout is checked only after a line is read from stdout; a silent child can block the reader past the configured timeout. The active process handle is assigned after `Popen`, so an immediate stop can occur before the handle is available. Stop marks the global operation as not running before confirming the child has exited, which can allow a second operation to start while the first is still terminating. Only the direct child is terminated.
- **Risk:** Hung operations, overlapping device operations, orphaned child processes, and inconsistent progress state. Concurrent device operations can be particularly unsafe during firmware maintenance.
- **Recommendation:** Implement a centralized process manager with a monotonic deadline independent of stdout activity, atomic operation reservation before thread start, explicit lifecycle states, process-tree termination on Windows, bounded graceful shutdown followed by forced termination, and a final wait/reap before releasing the operation lock.

### F-06 — Partition identifiers are not consistently validated

- **Severity:** High
- **Files:** `backend/mtk_module.py`, `backend/qualcomm_module.py`, `backend/spd_module.py`, `backend/huawei_module.py`, and `backend/adb_module.py`.
- **Evidence:** Several functions accept a free-form partition string and pass it to an external command. MediaTek and Qualcomm backup filenames also incorporate the supplied partition string into a path under the backups directory.
- **Risk:** Unexpected option-like values may alter external-tool argument parsing. Path separators and traversal-like values can affect generated backup paths. Even without shell execution, argument injection and unsafe output paths remain possible.
- **Recommendation:** Define a conservative partition-name validator (for example, an explicit allowlist/character policy appropriate to each supported tool), reject leading option prefixes and path separators, resolve output paths and verify they remain inside the intended backup directory. Do not use user input directly as a filesystem path component.

### F-07 — Firmware and loader inputs receive only basic existence checks

- **Severity:** High
- **Files:** `backend/adb_module.py`, `backend/samsung_module.py`, `backend/mtk_module.py`, `backend/qualcomm_module.py`, `backend/spd_module.py`, `backend/huawei_module.py`.
- **Evidence:** Most write paths check that a path exists, but do not consistently validate file type, expected format, size, checksum, package metadata, or device/model compatibility. Loader paths are not consistently checked as regular files.
- **Risk:** A wrong, corrupt, incomplete, or mismatched image can cause device failure. File existence alone is not a firmware integrity check.
- **Recommendation:** Add preflight validation: regular-file checks, format-specific parsing where possible, SHA-256 calculation and display, optional trusted-manifest verification, device/model compatibility checks where reliable metadata is available, and a final review of the exact target and image before any write.

### F-08 — Tool discovery can fall back to any executable found on PATH

- **Severity:** Medium
- **Files:** `backend/runner.py` (`resolve_tool`).
- **Evidence:** If no bundled executable is found, the resolver uses `shutil.which` without showing which executable was selected or validating its origin/version.
- **Risk:** The application may execute an unintended or replaced executable found earlier on the user's PATH.
- **Recommendation:** Show the resolved absolute path and version in Tool Manager; prefer verified bundled tools; make PATH fallback explicit and user-configurable; optionally verify hashes/signatures for bundled binaries.

### F-09 — Device scan errors are silently swallowed

- **Severity:** Medium
- **Files:** `backend/port_scanner.py` (`_query_wmi_pnp_names`, serial and USB enumeration, ADB/Fastboot scans).
- **Evidence:** Broad exception handlers return partial or empty results without retaining diagnostic detail.
- **Risk:** Users cannot distinguish “no device connected” from missing drivers, permission errors, missing dependencies, or scanner failure. This weakens supportability and can lead to unsafe assumptions about the selected device.
- **Recommendation:** Return structured per-scanner status and sanitized diagnostics. Keep scanning resilient, but do not silently discard the reason for a failed subsystem.

### F-10 — Runtime dependencies and packaging are not fully reproducible

- **Severity:** Medium
- **Files:** `requirements.txt`, `AyoubServiceTool.spec`, `.github/workflows/build_windows_exe.yml`, `tools/README_TOOLS.txt`.
- **Evidence:** `mtkclient` and `edl` are documented as optional manual installs rather than pinned, reproducible build dependencies. The spec bundles the `tools` directory, but the supplied archive contains only its README. Runtime tool availability therefore depends on the user's environment.
- **Risk:** Different users/builds may have different capabilities or execute unexpected PATH tools. The generated EXE may appear complete while some chipset modules are unavailable.
- **Recommendation:** Publish a dependency/tool manifest with versions, licensing, provenance and hashes. Build optional integrations as clearly marked capabilities and report missing components in the app. Do not claim a module is ready unless its dependencies are present and validated.

### F-11 — Serial-port selection validation is too permissive

- **Severity:** Medium
- **Files:** `backend/samsung_module.py` (`sam_diag`).
- **Evidence:** The backend checks only that the supplied string begins with `COM` before opening it.
- **Risk:** The bridge can be asked to open a COM port that was not returned by the scanner and may refer to an unrelated serial device.
- **Recommendation:** Validate the requested port against a fresh enumeration of available ports, normalize its format, and keep the AT diagnostic command fixed and read-only.

## Positive controls observed

- Subprocesses are generally invoked with argument lists rather than `shell=True`, reducing classic shell-injection exposure.
- Most firmware operations check for accepted terms and an ownership boolean before launch.
- The frontend log renderer uses `textContent` for log messages rather than HTML interpolation.
- Samsung slot names and ADB reboot modes have explicit allowlists.
- Python source files passed `compileall` in the audit environment.

These controls are useful but do not resolve the high-severity findings above.

## Verification performed and limitations

- Extracted and reviewed the supplied project archive.
- Reviewed the Python bridge, legal gate, process runner, chipset modules, port scanner, frontend rendering, and packaging configuration.
- Ran `python -m compileall -q main.py backend`: **PASS**.
- Performed static pattern review for subprocess calls, logging, HTML sinks, external dependencies, and ownership checks.
- No Windows runtime test, PyWebView runtime test, real USB/device test, firmware operation, or packaged EXE execution was performed. The audit environment is not a substitute for testing on a dedicated Windows test machine and non-production test devices.

## Remediation order for Phase 2

1. Fix F-01 and F-02 first: remove the remote executable dependency and eliminate HTML injection from device metadata.
2. Redesign F-03: backend-owned approval bound to the exact operation and parameters.
3. Fix F-04: redact sensitive values from commands and logs.
4. Implement F-05: reliable process lifecycle, deadlines, cancellation, and process-tree cleanup.
5. Fix F-06 and F-07: validate partition names, output paths, firmware files, and loaders before launching tools.
6. Address F-08 through F-11: verified tool discovery, diagnostic scan states, reproducible dependencies, and strict serial-port selection.

## Release gate

Do not label a build as Professional/Production-ready until the Critical and High findings are remediated and regression-tested on Windows with controlled test devices. Destructive operations must remain disabled in automated tests unless a dedicated test device and known-good test images are used.
