# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for building a lean portable Windows TurismoEditor.exe with icon."""

from pathlib import Path

ROOT = Path(SPECPATH)
SRC = ROOT / "src"
ICON_PATH = ROOT / "assets" / "turismo_editor.ico"
MANIFEST_PATH = ROOT / "assets" / "turismo_editor.manifest"

datas = [
    (str(SRC / "turismo_editor" / "data" / "profiles" / "gt2"), "turismo_editor/data/profiles/gt2"),
    (str(SRC / "turismo_editor" / "data" / "check_white.png"), "turismo_editor/data"),
    (str(SRC / "turismo_editor" / "data" / "turismo_logo.png"), "turismo_editor/data"),
]

excludes = [
    "tkinter",
    "unittest",
    "pytest",
    "PySide6.QtWebEngine",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebChannel",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DExtras",
    "PySide6.Qt3DAnimation",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQuickControls2",
    "PySide6.QtQml",
    "PySide6.QtQmlModels",
    "PySide6.QtQmlMeta",
    "PySide6.QtQmlWorkerScript",
    "PySide6.QtSql",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtSvg",
    "PySide6.QtSvgWidgets",
    "PySide6.QtNetwork",
    "PySide6.QtNetworkAuth",
    "PySide6.QtPrintSupport",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtPositioning",
    "PySide6.QtLocation",
    "PySide6.QtSensors",
    "PySide6.QtSerialPort",
    "PySide6.QtTest",
    "PySide6.QtXml",
    "PySide6.QtUiTools",
    "PySide6.QtScxml",
    "PySide6.QtStateMachine",
    "PySide6.QtRemoteObjects",
    "PySide6.QtWebSockets",
    "PySide6.QtHttpServer",
    "PySide6.QtGraphs",
    "PySide6.QtGraphsWidgets",
    "PySide6.QtSpatialAudio",
    "PySide6.QtTextToSpeech",
    # Unused stdlib C extensions (app is offline; hashlib falls back to built-in _sha2)
    "ssl",
    "_ssl",
    "_hashlib",
    "bz2",
    "_bz2",
    "lzma",
    "_lzma",
    "_zstd",
    "decimal",
    "_decimal",
]

a = Analysis(
    [str(SRC / "turismo_editor" / "app.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=1,
)

# Strip unused transitive Qt6/OpenSSL/compression binaries (pure Fusion Qt Widgets + PNG/ICO only).
# Keep qoffscreen.dll (0.11 MB) for automated headless smoke tests and qico.dll for .ico support.
_DROP_BINARIES = (
    "qpdf.dll",
    "qt6pdf.dll",
    "qt6qml.dll",
    "qt6qmlmeta.dll",
    "qt6qmlmodels.dll",
    "qt6qmlworkerscript.dll",
    "qt6quick.dll",
    "qt6network.dll",
    "opengl32sw.dll",
    "qdirect2d.dll",
    "qminimal.dll",
    "qmodernwindowsstyle.dll",
    "qtuiotouchplugin.dll",
    "qtvirtualkeyboardplugin.dll",
    "qsvgicon.dll",
    "qsvg.dll",
    "qwebp.dll",
    "qtiff.dll",
    "qtga.dll",
    "qwbmp.dll",
    "qicns.dll",
    "qgif.dll",
    "qjpeg.dll",
    "libcrypto-3.dll",
    "libssl-3.dll",
    "_hashlib.pyd",
    "_ssl.pyd",
    "_bz2.pyd",
    "_lzma.pyd",
    "_zstd.pyd",
    "_decimal.pyd",
)
a.binaries = [
    entry for entry in a.binaries
    if Path(entry[0]).name.lower() not in _DROP_BINARIES
]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="TurismoEditor",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICON_PATH) if ICON_PATH.is_file() else None,
    manifest=str(MANIFEST_PATH) if MANIFEST_PATH.is_file() else None,
)
