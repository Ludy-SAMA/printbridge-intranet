# -*- mode: python ; coding: utf-8 -*-

import os
from pathlib import Path


datas = [('backend/config.yaml', '.'), ('frontend/dist', 'frontend/dist')]
sumatra_dir = Path(os.environ.get('LOCALAPPDATA', '')) / 'SumatraPDF'
for filename in ('SumatraPDF.exe', 'libmupdf.dll'):
    path = sumatra_dir / filename
    if path.exists():
        datas.append((str(path), 'sumatra'))

a = Analysis(
    ['backend\\app\\main.py'],
    pathex=['backend'],
    binaries=[],
    datas=datas,
    hiddenimports=['win32com', 'win32com.client', 'win32print', 'pythoncom', 'PIL', 'PIL.Image', 'yaml', 'openpyxl', 'win32api', 'app.config', 'app.models', 'app.api', 'app.services', 'app.middleware'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='PrintBridge',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='PrintBridge',
)
