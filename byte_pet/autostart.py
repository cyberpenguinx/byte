"""Avvio automatico: Byte parte da solo quando entri nel computer.

  Linux    ~/.config/autostart/byte-pet.desktop (GNOME, KDE e gli altri desktop freedesktop)
  macOS    ~/Library/LaunchAgents/io.github.bytepet.Byte.plist
  Windows  la voce «Byte» in HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run
"""

import plistlib
import shutil
import sys
from pathlib import Path

from .config import _xdg, host_home_dir, in_flatpak
from .i18n import _

APP_ID = "io.github.bytepet.Byte"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "Byte"  # il nome della voce nel registro (i test ne usano un altro)


def autostart_file():
    """Dove sta l'avvio automatico (su Windows e' una voce del registro, non un file)."""
    if sys.platform == "win32":
        return Path(r"HKEY_CURRENT_USER") / RUN_KEY / RUN_VALUE
    if sys.platform == "darwin":
        return Path.home() / "Library" / "LaunchAgents" / f"{APP_ID}.plist"
    if in_flatpak():
        return host_home_dir(".config/autostart") / f"{APP_ID}.desktop"
    return _xdg("XDG_CONFIG_HOME", ".config") / "autostart" / "byte-pet.desktop"


def _quote(arg):
    """Virgolette per la riga Exec dei file .desktop, solo se servono."""
    if not any(c in arg for c in ' \t"\'\\$`'):
        return arg
    return '"' + arg.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`") + '"'


def autostart_args():
    """Il programma (e gli argomenti) con cui ripartire: lo stesso Byte che sta girando adesso."""
    if getattr(sys, "frozen", False):  # l'app pacchettizzata (Byte.exe, Byte.app)
        return [sys.executable]
    if in_flatpak():
        return ["flatpak", "run", APP_ID]
    here = Path(sys.executable).parent
    if sys.platform == "win32":
        pythonw = here / "pythonw.exe"  # senza la finestra nera del terminale
        return [str(pythonw if pythonw.is_file() else Path(sys.executable)), "-m", "byte_pet"]
    script = here / "byte-pet"  # il venv o pipx da cui stai usando Byte
    if script.is_file():
        return [str(script)]
    exe = shutil.which("byte-pet")
    if exe:
        return [exe]
    return [sys.executable, "-m", "byte_pet"]


def autostart_command():
    args = autostart_args()
    if sys.platform == "win32":
        return " ".join(f'"{a}"' if " " in a else a for a in args)
    return " ".join(_quote(a) for a in args)


def is_enabled():
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                winreg.QueryValueEx(key, RUN_VALUE)
            return True
        except OSError:
            return False
    return autostart_file().exists()


def set_autostart(on):
    """Attiva o disattiva l'avvio automatico. Restituisce dove l'ha scritto."""
    f = autostart_file()
    if sys.platform == "win32":
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if on:
                winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, RUN_VALUE)
                except FileNotFoundError:
                    pass
        return f
    if on:
        f.parent.mkdir(parents=True, exist_ok=True)
        if sys.platform == "darwin":
            f.write_bytes(plistlib.dumps({"Label": APP_ID, "ProgramArguments": autostart_args(),
                                          "RunAtLoad": True, "ProcessType": "Interactive"}))
        else:
            f.write_text("[Desktop Entry]\nType=Application\nName=Byte\n"
                         "Comment=" + _("Il pinguino che vive sul desktop") + "\n"
                         f"Exec={autostart_command()}\n"
                         "X-GNOME-Autostart-enabled=true\n"
                         "X-GNOME-Autostart-Delay=5\n", encoding="utf-8")
    elif f.exists():
        f.unlink()
    return f
