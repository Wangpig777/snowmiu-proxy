# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec - run from the project root (build.bat does this).

pyside6_desktop rules applied:
- Rule 43: sources under src/, PyInstaller invoked from project root
  (no __init__.py in the run directory).
- Rule 12: collect_submodules for the app package.
- Qt platform plugin (qwindows.dll) collected explicitly into
  PySide6/plugins/platforms - the missing-plugin failure that broke the
  earlier AURORA build must not recur. app.py also adds the bundled
  plugins dir to Qt's library path at startup as a second safety net.
- Rule 44: utf8_mode runtime option for non-ASCII node names.
- Rule 46: UPX disabled entirely (--noupx equivalent) to avoid Qt DLL
  corruption; size is acceptable for a desktop tool.
- onedir (COLLECT) instead of onefile: faster start, plugins stay visible.
- data/default-subscription.txt (personal built-in subscription, secret
  token) is deliberately NOT bundled here; build.bat / CI create an empty
  data/ folder next to the exe and a personal package drops the file in
  afterwards. It must never enter the repo or a public build.
"""
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

project_root = Path(SPECPATH)
sys.path.insert(0, str(project_root / "src"))

# --- explicitly collect Qt platform plugins -------------------------------
_assets = project_root / "src" / "clash_clone" / "assets"

# Icon bootstrap: snowmiu.ico / snowmiu-icon.png are binary and cannot go
# through text snapshot pushes, so the repo carries them as base64 chunks
# under assets-b64/. Decode them here at build time when missing (CI).
import base64 as _b64
for _name in ("snowmiu.ico", "snowmiu-icon.png"):
    _target = _assets / _name
    if not _target.is_file():
        _chunks = sorted((project_root / "assets-b64").glob(_name + ".b64.*"))
        if _chunks:
            _target.parent.mkdir(parents=True, exist_ok=True)
            _target.write_bytes(_b64.b64decode(
                "".join(c.read_text() for c in _chunks)))

datas = [(str(_assets / "winter.jpg"), "clash_clone/assets"),
         (str(_assets / "snowmiu-icon.png"), "clash_clone/assets"),
         (str(_assets / "snowmiu.ico"), "clash_clone/assets")]
try:
    import PySide6

    pyside_dir = Path(PySide6.__file__).resolve().parent
    platforms_dir = pyside_dir / "plugins" / "platforms"
    if platforms_dir.is_dir():
        for plugin in platforms_dir.glob("*.dll"):
            datas.append((str(plugin), "PySide6/plugins/platforms"))
    styles_dir = pyside_dir / "plugins" / "styles"
    if styles_dir.is_dir():
        for plugin in styles_dir.glob("*.dll"):
            datas.append((str(plugin), "PySide6/plugins/styles"))
except ImportError:
    pass

hiddenimports = collect_submodules("clash_clone") + [
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "yaml",
]

a = Analysis(
    [str(project_root / "src" / "main.py")],
    pathex=[str(project_root / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtQml"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SnowMiu",
    icon=str(_assets / "snowmiu.ico"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    runtime_options=["utf8_mode=1"],
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="SnowMiu",
)
