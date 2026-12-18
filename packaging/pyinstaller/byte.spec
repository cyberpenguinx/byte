# PyInstaller: crea Byte.exe (Windows, un file solo) o Byte.app (macOS).
#
#   pip install . pyinstaller
#   pyinstaller --noconfirm packaging/pyinstaller/byte.spec
#
# Il risultato e' in dist/.
import sys
import tomllib
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

ROOT = Path(SPECPATH).resolve().parents[1]  # noqa: F821 (SPECPATH lo definisce PyInstaller)
ICONS = ROOT / "packaging" / "icons"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]

if sys.platform == "darwin":
    hidden = ["byte_pet.watch_mac"]
elif sys.platform == "win32":
    hidden = ["byte_pet.watch_windows"]
else:
    hidden = ["byte_pet.desktop"]

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "pyinstaller" / "launch.py")],
    pathex=[str(ROOT)],
    datas=collect_data_files("byte_pet"),  # personaggi, accessori, estensione GNOME, script KWin
    hiddenimports=hidden,
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml",
              "PySide6.QtQuick", "PySide6.Qt3DCore", "PySide6.QtPdf", "PySide6.QtMultimedia"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821

if sys.platform == "darwin":
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Byte", console=False,  # noqa: F821
              icon=str(ICONS / "byte.icns"))
    coll = COLLECT(exe, a.binaries, a.datas, name="Byte")  # noqa: F821
    app = BUNDLE(  # noqa: F821
        coll,
        name="Byte.app",
        icon=str(ICONS / "byte.icns"),
        bundle_identifier="io.github.bytepet.Byte",
        version=VERSION,
        info_plist={
            "CFBundleName": "Byte",
            "CFBundleDisplayName": "Byte",
            "CFBundleShortVersionString": VERSION,
            "LSUIElement": True,  # niente icona nel Dock: Byte sta nella barra dei menu
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "12.0",
        },
    )
else:
    exe = EXE(  # noqa: F821
        pyz, a.scripts, a.binaries, a.datas, [],
        name="Byte",
        console=False,  # niente finestra nera del terminale
        icon=str(ICONS / "byte.ico"),
        upx=False,
    )
