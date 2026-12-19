"""Test di Byte: girano senza schermo (Qt "offscreen") su Linux, macOS e Windows.

    pip install -e . pytest
    pytest
"""

import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

# Tutto quello che Byte scrive finisce in una cartella temporanea, mai nella tua home.
_HOME = Path(tempfile.mkdtemp(prefix="byte-test-"))
os.environ["XDG_DATA_HOME"] = str(_HOME / "data")
os.environ["XDG_CONFIG_HOME"] = str(_HOME / "config")
os.environ["APPDATA"] = str(_HOME / "appdata")
if sys.platform == "darwin":
    os.environ["HOME"] = str(_HOME)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

EDP1, HDMI, EDP2 = QRect(0, 0, 2880, 1800), QRect(2880, 0, 3840, 2160), QRect(0, 1800, 2880, 1800)


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


class FakeWatcher:
    """Un desktop finto: decidiamo noi che app hai aperto, se c'e' un video, ecc."""

    def __init__(self):
        self.state = {"source": "gnome-helper", "windows": [], "focus": None, "video": False,
                      "video_app": None, "video_named": False, "dnd": False, "idle": 1.0,
                      "locked": False, "media_playing": [], "media_known": True}

    def focus(self, app, monitor, fullscreen=False, rect=None):
        w = {"rect": rect or QRect(monitor.x() + 200, monitor.y() + 100, 900, 700), "app": app,
             "fullscreen": fullscreen, "maximized": False, "focus": True, "monitor": monitor}
        self.state["windows"] = [w]
        self.state["focus"] = w
        return w

    def shutdown(self):
        pass


@pytest.fixture
def make_pet(app, tmp_path, monkeypatch):
    """Crea un Byte con i suoi file in tmp_path, schermi finti e suoni/notifiche finti."""
    from byte_pet import pet as petmod
    from byte_pet.assistant import Assistant
    from byte_pet.brain import Brain
    from byte_pet.config import Config

    calls = {"sounds": [], "notes": []}
    monkeypatch.setattr(petmod, "play_alarm_sound", lambda: calls["sounds"].append("alarm"))
    monkeypatch.setattr(petmod, "desktop_notification", lambda t, b: calls["notes"].append(b))
    monkeypatch.setattr(petmod, "Assistant", lambda cfg: Assistant(cfg, path=tmp_path / "assistant.json"))
    made = []

    def make(screens=(EDP1, HDMI, EDP2), rules_text=None, language="it"):
        if rules_text is not None:
            (tmp_path / "regole.toml").write_text(rules_text, encoding="utf-8")
            os.chmod(tmp_path / "regole.toml", 0o600)
        cfg = Config(tmp_path / "config.json")
        cfg["language"] = language
        pet = petmod.BytePet(Brain(tmp_path / "memory.json"), cfg, watch_desktop=False)
        pet.timer.stop()
        fw = FakeWatcher()
        pet.watcher = fw
        pet.attention.watcher = fw
        pet.show()
        pet.world.set_screens(list(screens))
        pet._screen_rects = lambda: list(screens)
        pet._respawn(screens[-1], screens[-1].center().x(), on_ground=True)
        pet.bubble_until = 0
        pet.calls = calls
        pet.fw = fw
        made.append(pet)
        return pet

    yield make
    from byte_pet.i18n import set_language
    set_language("it")
    for p in made:
        p.rules.timer.stop()
        p.assistant.timer.stop() if hasattr(p.assistant, "timer") else None
        p.hide()
        p.deleteLater()


def run(pet, frames):
    for _ in range(frames):
        pet.step()


def settle(pet, frames=240):
    """Lascia a Byte il tempo di arrivare dove vuole e addormentarsi."""
    pet._last_touch = 0
    for i in range(frames):
        if i % 30 == 0:
            pet._nap_checked = 0
        pet.step()


def wait(app, seconds):
    t = time.time()
    while time.time() - t < seconds:
        app.processEvents()
        time.sleep(0.01)
