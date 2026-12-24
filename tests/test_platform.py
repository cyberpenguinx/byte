"""Le parti che cambiano da un sistema all'altro: girano davvero sul sistema dei test."""

import sys

from byte_pet import autostart, system
from byte_pet.accessories import all_accessories, dress
from byte_pet.config import config_dir, data_dir
from byte_pet.skins import list_skins, load_skin, skin_anchors
from byte_pet.sprites import load_sprites


def test_data_folders_follow_the_system():
    if sys.platform == "win32":
        assert data_dir().name == "Byte" and "appdata" in str(data_dir()).lower()
    elif sys.platform == "darwin":
        assert "Application Support" in str(data_dir())
    else:
        assert str(config_dir()).endswith("byte")


def test_battery_does_not_crash():
    level, plugged = system.battery()
    assert level is None or 0 <= level <= 100


def test_autostart_points_to_this_byte():
    args = autostart.autostart_args()
    assert args and all(isinstance(a, str) for a in args)


def test_autostart_on_and_off(monkeypatch):
    monkeypatch.setattr(autostart, "RUN_VALUE", "ByteTest")  # su Windows non tocca la voce vera
    autostart.set_autostart(True)
    assert autostart.is_enabled()
    autostart.set_autostart(False)
    assert not autostart.is_enabled()


def test_desktop_watcher_runs_here(app):
    from byte_pet.watchers import make_watcher

    w = make_watcher(lambda: [s.availableGeometry() for s in app.screens()])
    w.timer.stop()
    st = w.state
    expected = {"win32": "windows", "darwin": "macos"}.get(sys.platform)
    if expected:
        assert w.error is None, w.error
        assert st["source"] == expected
        assert isinstance(st["windows"], list)
        assert st["idle"] is None or st["idle"] >= 0
    for win in st["windows"]:
        assert {"rect", "app", "fullscreen", "maximized", "focus", "monitor"} <= set(win)
    w.shutdown() if hasattr(w, "shutdown") else None


def test_every_character_and_accessory_draws(app):
    accs = all_accessories()
    for sid in list(list_skins()):
        palette, frames = load_skin(sid)
        for aid, data in accs.items():
            f2, p2 = dress(frames, palette, skin_anchors(sid), {data["slot"]: aid})
            load_sprites(4, p2, f2)


def test_dpi_from_x11_resources(monkeypatch):
    from types import SimpleNamespace

    from byte_pet.pet import scale_for_dpi

    monkeypatch.setattr(system, "IS_LINUX", True)
    monkeypatch.setattr(system.shutil, "which", lambda name: name)
    out = 'RESOURCE_MANAGER(STRING) = "Xft.antialias:\\t1\\nXft.dpi:\\t192\\nXft.hinting:\\t1\\n"'
    monkeypatch.setattr(system.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=out))
    assert system.x11_dpi() == 192 and scale_for_dpi(192) == 8 and scale_for_dpi(96) == 4
    out = "RESOURCE_MANAGER:  not found."  # all'accesso puo' non esserci ancora
    assert system.x11_dpi() is None
