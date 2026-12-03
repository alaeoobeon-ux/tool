# -*- mode: python ; coding: utf-8 -*-
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT_DIR = str(Path(SPECPATH).resolve())
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

datas = [
    (str(Path(ROOT_DIR) / 'frontend'), 'frontend'),
    (str(Path(ROOT_DIR) / 'assets'), 'assets'),
    (str(Path(ROOT_DIR) / 'tools'), 'tools'),
]
binaries = []
hiddenimports = [
    'backend',
    'backend.adb_module',
    'backend.approval_tokens',
    'backend.bridge',
    'backend.device_safety',
    'backend.diagnostics_module',
    'backend.huawei_module',
    'backend.input_security',
    'backend.legal_gate',
    'backend.localization_module',
    'backend.mtk_module',
    'backend.port_scanner',
    'backend.qualcomm_module',
    'backend.runner',
    'backend.samsung_module',
    'backend.security_logging',
    'backend.spd_module',
    'backend.tools_health',
    'webview',
    'webview.platforms.edgechromium',
    'webview.platforms.winforms',
    'clr_loader',
    'pythonnet',
    'bottle',
    'proxy_tools',
    'serial',
    'serial.tools.list_ports',
    'usb',
    'usb.core',
    'wmi',
]

try:
    hiddenimports += collect_submodules('backend')
except Exception:
    pass

for pkg in ('webview', 'clr_loader', 'pythonnet'):
    try:
        p_datas, p_bins, p_hidden = collect_all(pkg)
        datas += p_datas
        binaries += p_bins
        hiddenimports += p_hidden
    except Exception:
        pass

hiddenimports = sorted(set(hiddenimports))

a = Analysis(
    [str(Path(ROOT_DIR) / 'main.py')],
    pathex=[ROOT_DIR],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'pytest'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Ayoub_Service_Tool',
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(Path(ROOT_DIR) / 'assets' / 'ak_logo.ico'),
    version=str(Path(ROOT_DIR) / 'version_info.txt'),
)
