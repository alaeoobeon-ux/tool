# AK Professional — Phase 3 Command Security & Input Validation

## Implemented

- Added `backend/input_security.py` with centralized validation for partition identifiers, existing regular files, optional loader files, and Windows COM port names.
- Added strict argument-vector validation in `backend/runner.py`: non-empty argument lists, bounded argument count/length, NUL rejection, and a bounded timeout range.
- Kept process creation explicitly `shell=False`; commands continue to be passed as argument arrays rather than shell command strings.
- Redacted credential-like command arguments in command log previews, including the Huawei Fastboot OEM unlock code.
- Hardened bundled tool resolution against path traversal in tool names/subfolder inputs and resolve candidates to absolute paths.
- Applied partition and file validation to ADB/Fastboot, MediaTek, Qualcomm, Unisoc, and Huawei operations; validated Qualcomm memory type and loader paths.
- Validated Samsung slot mappings and COM port format.
- Escaped externally sourced USB/COM device fields before inserting them into HTML table markup.
- Added focused regression tests for validation and log redaction.

## Verification performed

- `python -m compileall -q .`
- `python -m unittest discover -s tests -v`

All 9 tests passed in the current Python environment.

## Important limitations

- This is input hardening, not a guarantee that firmware is authentic or compatible with a particular device.
- The UI ownership checkbox is a user-intent safeguard, not a security boundary against a person who can directly invoke the local PyWebView bridge.
- External executables found through the system `PATH` remain dependent on the machine's PATH configuration and software installation hygiene.
- Qualcomm XML files are checked for existence, extension, and size; their semantic contents and referenced image files are not yet fully audited.
- No real Windows hardware, USB device, or firmware write operation was used for testing.
- The frontend still loads Tailwind from a CDN; offline asset hardening is a separate task.

## Recommended next steps

1. Phase 4: sensitive-data handling and structured audit logging.
2. Add firmware manifest/hash verification and compatibility checks before any write operation.
3. Review the PyWebView bridge exposure and local application trust model.
4. Test packaging and process-tree cleanup on supported Windows versions.
