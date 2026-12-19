"""Percorsi e impostazioni di Byte.

Dove stanno i file:
  Linux    ~/.config/byte/ (impostazioni, regole) e ~/.local/share/byte/ (memoria, timer)
  macOS    ~/Library/Application Support/Byte/
  Windows  %APPDATA%\\Byte\\
"""

import copy
import json
import os
import sys
from pathlib import Path

DEFAULTS = {
    "language": "auto",  # "auto" (come il sistema), "it" o "en"
    "skin": "byte",
    # quando sparire del tutto
    "hide_on_fullscreen": True,
    "hide_on_video": True,
    "hide_on_dnd": True,
    # quando stare tranquillo (niente fumetti, niente corse, si sposta su un altro schermo)
    "quiet_while_working": True,
    # Byte parla solo per rispondere a click, trascinamenti e comandi del menu
    "talk_only_when_touched": True,
    # skin di stagione (es. berretto a Natale) che si mettono e tolgono da sole
    "seasonal_skins": True,
    # accessori scelti per slot: null = automatico (vestito di stagione), "none" = niente
    "accessories": {"head": None, "eyes": None, "neck": None},
    # mentre lavori, guardi un video, giochi o hai «Non disturbare»: dorme in un angolo invece di sparire
    "nap_instead_of_hiding": True,
    # suono quando scade un timer
    "timer_sound": True,
    "work_minutes_before_quiet": 3,
    "break_reminder_minutes": 90,
    # frasi generate da un modello locale (Ollama); spento di default
    "llm": {"enabled": False, "url": "http://localhost:11434", "model": "llama3.2:1b"},
    # app che contano come "lavoro" o "svago" oltre a quelle predefinite (nome WM_CLASS)
    "extra_work_apps": [],
    "extra_fun_apps": [],
}


def _xdg(var, fallback):
    return Path(os.environ.get(var) or Path.home() / fallback)


def in_flatpak():
    return bool(os.environ.get("FLATPAK_ID"))


def host_home_dir(relative):
    """Una cartella vera della home (in Flatpak XDG_* punta dentro ~/.var/app)."""
    return Path.home() / relative


def _app_dir():
    """macOS e Windows: una cartella sola per tutto, dove il sistema se la aspetta."""
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "Byte"
    return Path.home() / "Library" / "Application Support" / "Byte"


def data_dir():
    if sys.platform in ("win32", "darwin"):
        return _app_dir()
    return _xdg("XDG_DATA_HOME", ".local/share") / "byte"


def config_dir():
    if sys.platform in ("win32", "darwin"):
        return _app_dir()
    return _xdg("XDG_CONFIG_HOME", ".config") / "byte"


def _merge(base, extra):
    out = copy.deepcopy(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


class Config(dict):
    def __init__(self, path=None):
        self.path = Path(path) if path else config_dir() / "config.json"
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            loaded = {}
        super().__init__(_merge(DEFAULTS, loaded))

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self, indent=2, ensure_ascii=False), encoding="utf-8")
