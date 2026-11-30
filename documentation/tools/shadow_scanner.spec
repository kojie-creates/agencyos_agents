# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Shadow AI Discovery Scanner binary.

Build:
    pyinstaller tools/shadow_scanner.spec

Output:
    dist/shadow-scanner     (Linux/macOS)
    dist/shadow-scanner.exe (Windows)
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path.cwd()

a = Analysis(
    [str(PROJECT_ROOT / "tools" / "shadow_scanner_entry.py")],
    pathex=[str(PROJECT_ROOT)],
    binaries=[],
    datas=[],
    hiddenimports=[
        "runtime.discovery",
        "runtime.discovery.scanner",
        "runtime.discovery.schema",
        "runtime.discovery.fingerprints",
        "runtime.discovery.risk_classifier",
        "runtime.discovery.report_generator",
        "runtime.discovery.witness_bridge",
        "runtime.discovery.config_source",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "PIL",
        "cv2",
        "torch",
        "tensorflow",
        "transformers",
        "notebook",
        "jupyter",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="shadow-scanner",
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
