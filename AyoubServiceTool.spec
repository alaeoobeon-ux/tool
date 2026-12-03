# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas = [('frontend', 'frontend'), ('assets', 'assets'), ('tools', 'tools')]
binaries = []
hiddenimports = [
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

for pkg in ('webview', 'clr_loader', 'pythonnet'):
    try:
        p_datas, p_bins, p_hidden = collect_all(pkg)
        datas += p_datas
        binaries += p_bins
        hiddenimports += p_hidden
    except Exception:
        pass

a = Analysis(
    ['main.py'],
    pathex=[],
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
    icon='assets/ak_logo.ico',
    version='version_info.txt',
)
