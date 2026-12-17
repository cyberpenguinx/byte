"""Avvio automatico: Byte parte da solo quando entri nel desktop (GNOME, KDE e gli altri desktop freedesktop)."""

import shutil
import sys
from pathlib import Path

from .config import _xdg, host_home_dir, in_flatpak


def autostart_file():
    if in_flatpak():
        return host_home_dir(".config/autostart") / "io.github.bytepet.Byte.desktop"
    return _xdg("XDG_CONFIG_HOME", ".config") / "autostart" / "byte-pet.desktop"


def _quote(arg):
    """Virgolette per la riga Exec dei file .desktop, solo se servono."""
    if not any(c in arg for c in ' \t"\'\\$`'):
        return arg
    return '"' + arg.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`") + '"'


def autostart_command():
    """Il comando con cui ripartire: lo stesso Byte che sta girando adesso (anche dentro un venv)."""
    if in_flatpak():
        return "flatpak run io.github.bytepet.Byte"
    script = Path(sys.executable).parent / "byte-pet"  # il venv o pipx da cui stai usando Byte
    if script.is_file():
        return _quote(str(script))
    exe = shutil.which("byte-pet")
    if exe:
        return _quote(exe)
    return f"{_quote(sys.executable)} -m byte_pet"


def is_enabled():
    return autostart_file().exists()


def set_autostart(on):
    """Attiva o disattiva l'avvio automatico. Restituisce il file .desktop."""
    f = autostart_file()
    if on:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("[Desktop Entry]\nType=Application\nName=Byte\n"
                     "Comment=Il pinguino che vive sul desktop\n"
                     f"Exec={autostart_command()}\n"
                     "X-GNOME-Autostart-enabled=true\n"
                     "X-GNOME-Autostart-Delay=5\n")
    elif f.exists():
        f.unlink()
    return f
