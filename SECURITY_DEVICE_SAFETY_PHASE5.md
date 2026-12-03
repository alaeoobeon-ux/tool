# AK Professional — Phase 5: Device Safety & Firmware Preflight

## Implemented

- Added `backend/device_safety.py` with reusable preflight helpers.
- Firmware images are checked for existence, regular-file status, allowed extension where applicable, non-zero size, and an 8 GiB maximum by default.
- SHA-256 is calculated for accepted firmware files and can be compared against a caller-supplied 64-character hexadecimal checksum.
- Qualcomm QFIL XML inputs must be readable, non-empty, well-formed XML, no larger than 20 MiB, and must not contain DTD/entity declarations.
- ADB and Fastboot device-list parsers were added.
- Added `BridgeAPI.device_preflight()` for read-only discovery. It reports whether exactly one ready transport/device was detected and warns that serial discovery is not ownership or firmware-compatibility verification.
- Flash operations using individual `.img` files (ADB/Fastboot, MediaTek, Unisoc, Huawei) now perform firmware preflight and log the SHA-256.
- Samsung Heimdall slot files now receive non-empty, size-bound, SHA-256 preflight checks.
- Legal acceptance parsing now requires an exact `ACCEPTED=TRUE` line; ownership confirmation must be the boolean `True`, not merely a truthy value.

## Important limitations

- A SHA-256 digest proves file identity/integrity relative to a trusted checksum; it does not prove that the file is official, safe, or compatible with the connected model.
- The current project does not have a trusted OEM firmware manifest/catalog, so model/chipset compatibility is explicitly reported as unverified. No automatic claim of compatibility is made.
- Device preflight identifies ADB/Fastboot transport and serial only. It does not authenticate ownership or prove that a connected device is the intended target.
- QFIL XML is syntax/DTD checked, but referenced payload paths and partition semantics are not fully validated in this phase.
- Windows device discovery, driver behavior, and actual hardware workflows still require controlled testing on Windows with test devices.
- No flashing or unlocking operations were executed during these tests.

## Verification

Run:

```bash
python -m unittest discover -s tests -v
python -m compileall -q .
```

