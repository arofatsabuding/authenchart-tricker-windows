# -*- mode: python ; coding: utf-8 -*-
# build: .venv\Scripts\python.exe -m PyInstaller AuthenTricker.spec --noconfirm --distpath dist-release --workpath build

a = Analysis(
    ['tray_runner.py'],
    pathex=[],
    binaries=[],
    datas=[('app.png', '.'), ('app.ico', '.'), ('logo.png', '.')],
    hiddenimports=[
        'pymysql',
        'win32crypt', 'win32event', 'win32api', 'winerror', 'pywintypes',
        'pystray._win32', 'PIL.ImageOps', 'PIL.ImageDraw', 'PIL.ImageTk',
        'checker', 'ui_popup', 'ui_settings', 'history', 'ui_theme', 'rules_db', 'ui_update', 'autostart',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tests'],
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
    name='AuthenTricker',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['app.ico'],
)
