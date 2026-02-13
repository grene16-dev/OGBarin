# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['tools\\launcher\\launcher.py'],
    pathex=['C:\\Users\\John\\Documents\\OGBarin'],
    binaries=[],
    datas=[('backend\\data', 'backend\\data'), ('backend\\web', 'backend\\web')],
    hiddenimports=['backend.run_server', 'backend.server', 'backend.main', 'backend.barin.engine'],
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
    a.binaries,
    a.datas,
    [],
    name='OGBarin Launcher',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
