"""Cosa succede sul desktop: finestre, app in primo piano, video, "Non disturbare", se ci sei.

Byte guarda solo:
  - il nome dell'app in primo piano (es. "code", "firefox") e se e' a schermo intero
  - la posizione delle finestre, per camminarci sopra
  - quali player stanno riproducendo qualcosa (MPRIS: browser, mpv, VLC, Spotify...)
  - se qualche programma sta bloccando il salvaschermo (lo fanno i player video)
  - se "Non disturbare" e' attivo
  - da quanti secondi non tocchi mouse e tastiera, e se lo schermo e' bloccato
Mai titoli delle finestre, testo, tasti premuti o schermate.

Fonti per app e finestre, in ordine:
  1. estensione GNOME "Byte helper" (GNOME su Wayland o X11)
  2. script KWin che Byte carica da solo (KDE Plasma 5 e 6)
  3. xprop/xwininfo (sessioni X11)
  4. nessuna: Byte funziona lo stesso, ma non sa che app usi
"""

import json
import os
import re
import shutil
import subprocess
import threading
import time

from pathlib import Path

from PySide6.QtCore import ClassInfo, QObject, QProcess, QRect, QTimer, Slot
from PySide6.QtDBus import QDBusConnection, QDBusInterface

from .config import data_dir

HELPER_NAME = "io.github.bytepet.Helper"
HELPER_PATH = "/io/github/bytepet/Helper"
HELPER_UUID = "bytepet-helper@bytepet.github.io"

BYTE_SERVICE = "io.github.bytepet.Byte"
BYTE_PATH = "/Byte"
KWIN_SCRIPT = Path(__file__).parent / "kwin" / "main.js"
KWIN_PLUGIN = "bytepet-helper"

# programmi che bloccano il salvaschermo ma non sono video
IGNORED_INHIBITORS = ("claude", "byte", "gnome-bedtime", "caffeine", "gnome-settings-daemon")


def _bbox(rects):
    r = QRect(rects[0])
    for x in rects[1:]:
        r = r.united(x)
    return r


@ClassInfo({"D-Bus Interface": BYTE_SERVICE})
class KdeBridge(QObject):
    """Riceve lo stato delle finestre dallo script KWin."""

    def __init__(self):
        super().__init__()
        self.data = None

    @Slot(str)
    def UpdateState(self, payload):  # noqa: N802 (nome del metodo D-Bus)
        try:
            self.data = json.loads(payload)
        except json.JSONDecodeError:
            pass


class DesktopWatcher(QObject):
    """Aggiorna `self.state` circa una volta al secondo, senza bloccare l'interfaccia."""

    def __init__(self, screens_fn, parent=None):
        super().__init__(parent)
        self.screens_fn = screens_fn  # restituisce i QRect degli schermi (coordinate native)
        self.bus = QDBusConnection.sessionBus()
        self.state = {"source": "none", "windows": [], "focus": None, "video": False,
                      "video_app": None, "video_named": False, "dnd": False,
                      "idle": None, "locked": False, "media_playing": [], "media_known": True}
        self._x11 = os.environ.get("XDG_SESSION_TYPE") == "x11" and shutil.which("xprop") and shutil.which("xwininfo")
        self._x11_state = None
        self._x11_lock = threading.Lock()
        if self._x11:
            threading.Thread(target=self._x11_loop, daemon=True).start()

        self.kde = None
        if self._service_registered("org.kde.KWin"):
            self._start_kwin_script()

        self._dnd_proc = None
        self._ticks = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(1000)
        self.poll()

    # ---------- ciclo ----------
    def poll(self):
        self._ticks += 1
        helper = self._poll_helper()
        if helper is not None:
            self.state.update(source="gnome-helper", **helper)
        elif self.kde is not None and self.kde.data is not None:
            self.state.update(source="kwin", **self._from_helper(self.kde.data))
        elif self._x11:
            with self._x11_lock:
                x11 = self._x11_state
            if x11 is not None:
                self.state.update(source="x11", **x11)
        else:
            self.state.update(source="none", windows=[], focus=None)
        if self._ticks % 3 == 1:
            self._poll_inhibitors()
            self._poll_dnd()
        if self._ticks % 2 == 1:
            self._poll_media()
        self._poll_presence()

    def _service_registered(self, name):
        iface = self.bus.interface()
        return bool(iface and iface.isServiceRegistered(name).value())

    def helper_available(self):
        return self._service_registered(HELPER_NAME)

    def _call(self, service, path, interface, method, *args, timeout=300):
        """Chiamata D-Bus; restituisce il primo valore della risposta o None."""
        iface = QDBusInterface(service, path, interface, self.bus)
        if not iface.isValid():
            return None
        iface.setTimeout(timeout)
        out = iface.call(method, *args).arguments()
        return out[0] if out else None

    # ---------- KDE ----------
    def _start_kwin_script(self):
        self.kde = KdeBridge()
        self.bus.registerService(BYTE_SERVICE)
        self.bus.registerObject(BYTE_PATH, self.kde, QDBusConnection.ExportAllSlots)
        scripting = ("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting")
        self._call(*scripting, "unloadScript", KWIN_PLUGIN)
        script = data_dir() / "kwin" / "main.js"
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text(KWIN_SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
        self._call(*scripting, "loadScript", str(script), KWIN_PLUGIN)
        self._call(*scripting, "start")

    def shutdown(self):
        if self.kde is not None:
            self._call("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript", KWIN_PLUGIN)

    # ---------- cosa sta suonando (MPRIS) ----------
    def _poll_media(self):
        """Nomi dei player che stanno riproducendo qualcosa, es. ['firefox', 'mozilla firefox']."""
        iface = self.bus.interface()
        names = iface.registeredServiceNames().value() if iface else []
        playing = []
        for name in names or []:
            if not name.startswith("org.mpris.MediaPlayer2."):
                continue
            player = QDBusInterface(name, "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player", self.bus)
            if not player.isValid() or player.property("PlaybackStatus") != "Playing":
                continue
            root = QDBusInterface(name, "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2", self.bus)
            words = [name[len("org.mpris.MediaPlayer2."):]]
            for prop in ("DesktopEntry", "Identity"):
                value = root.property(prop) if root.isValid() else None
                if isinstance(value, str) and value:
                    words.append(value)
            playing.append(" ".join(words).lower())
        self.state["media_playing"] = playing

    # ---------- ci sei? ----------
    def _poll_presence(self):
        idle_ms = self._call("org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core",
                             "org.gnome.Mutter.IdleMonitor", "GetIdletime")
        if idle_ms is None:  # KDE e altri: interfaccia standard (KDE risponde in millisecondi)
            idle_ms = self._call("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver",
                                 "org.freedesktop.ScreenSaver", "GetSessionIdleTime")
        self.state["idle"] = int(idle_ms) / 1000 if isinstance(idle_ms, int) else None
        locked = self._call("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver", "org.gnome.ScreenSaver", "GetActive")
        if locked is None:
            locked = self._call("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver",
                                "org.freedesktop.ScreenSaver", "GetActive")
        self.state["locked"] = bool(locked)

    # ---------- estensione GNOME ----------
    def _poll_helper(self):
        if not self.helper_available():
            return None
        iface = QDBusInterface(HELPER_NAME, HELPER_PATH, HELPER_NAME, self.bus)
        iface.setTimeout(400)
        reply = iface.call("GetState")
        args = reply.arguments()
        if not args or not isinstance(args[0], str):
            return None
        try:
            data = json.loads(args[0])
        except json.JSONDecodeError:
            return None
        return self._from_helper(data)

    def _from_helper(self, data):
        """Converte le coordinate di GNOME (logiche) in quelle native usate da Byte."""
        screens = self.screens_fn()
        mons = [QRect(m["x"], m["y"], m["w"], m["h"]) for m in data.get("monitors", [])]
        if not screens or not mons:
            return {"windows": [], "focus": None}
        qt_box, gn_box = _bbox(screens), _bbox(mons)
        fx = qt_box.width() / max(1, gn_box.width())
        fy = qt_box.height() / max(1, gn_box.height())

        def conv(x, y, w, h):
            return QRect(round(qt_box.x() + (x - gn_box.x()) * fx), round(qt_box.y() + (y - gn_box.y()) * fy),
                         round(w * fx), round(h * fy))

        mon_rects = [conv(m.x(), m.y(), m.width(), m.height()) for m in mons]
        windows, focus = [], None
        for w in data.get("windows", []):
            win = {
                "rect": conv(w["x"], w["y"], w["w"], w["h"]),
                "app": w.get("app", ""),
                "fullscreen": bool(w.get("fullscreen")),
                "maximized": bool(w.get("maximized")),
                "focus": bool(w.get("focus")),
            }
            idx = w.get("monitor", -1)
            win["monitor"] = mon_rects[idx] if 0 <= idx < len(mon_rects) else None
            windows.append(win)
            if win["focus"]:
                focus = win
        out = {"windows": windows, "focus": focus}
        if "dnd" in data:
            out["dnd"] = bool(data["dnd"])
        return out

    # ---------- X11 ----------
    def _run(self, *cmd):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=1).stdout
        except (subprocess.SubprocessError, OSError):
            return ""

    def _x11_loop(self):
        while True:
            try:
                state = self._x11_snapshot()
            except Exception:  # un'occhiata andata male non deve fermare Byte
                state = None
            with self._x11_lock:
                self._x11_state = state
            time.sleep(1.5)

    def _x11_snapshot(self):
        root = self._run("xprop", "-root", "_NET_ACTIVE_WINDOW", "_NET_CLIENT_LIST_STACKING", "_NET_CURRENT_DESKTOP")
        active = re.search(r"_NET_ACTIVE_WINDOW\(WINDOW\): window id # (0x[0-9a-f]+)", root)
        active = int(active.group(1), 16) if active else 0
        stack = re.search(r"_NET_CLIENT_LIST_STACKING\(WINDOW\): window id # (.*)", root)
        ids = [int(x.strip(), 16) for x in stack.group(1).split(",")] if stack else []
        desk = re.search(r"_NET_CURRENT_DESKTOP\(CARDINAL\) = (\d+)", root)
        desk = int(desk.group(1)) if desk else None
        screens = self.screens_fn()
        windows, focus = [], None
        for wid in ids:
            props = self._run("xprop", "-id", hex(wid), "WM_CLASS", "_NET_WM_STATE",
                              "_NET_WM_WINDOW_TYPE", "_NET_WM_DESKTOP")
            if "_NET_WM_WINDOW_TYPE_NORMAL" not in props and "_NET_WM_WINDOW_TYPE(ATOM)" in props:
                continue
            if "_NET_WM_STATE_HIDDEN" in props:
                continue
            d = re.search(r"_NET_WM_DESKTOP\(CARDINAL\) = (\d+)", props)
            if d and desk is not None and int(d.group(1)) not in (desk, 0xFFFFFFFF):
                continue
            info = self._run("xwininfo", "-id", hex(wid))
            nums = {k: int(v) for k, v in re.findall(r"(Absolute upper-left [XY]|Width|Height):\s+(-?\d+)", info)}
            if len(nums) < 4:
                continue
            rect = QRect(nums["Absolute upper-left X"], nums["Absolute upper-left Y"], nums["Width"], nums["Height"])
            cls = re.search(r'WM_CLASS\(STRING\) = "[^"]*", "([^"]*)"', props)
            win = {
                "rect": rect,
                "app": cls.group(1).lower() if cls else "",
                "fullscreen": "_NET_WM_STATE_FULLSCREEN" in props,
                "maximized": "_NET_WM_STATE_MAXIMIZED_VERT" in props and "_NET_WM_STATE_MAXIMIZED_HORZ" in props,
                "focus": wid == active,
                "monitor": next((s for s in screens if s.contains(rect.center())), None),
            }
            windows.append(win)
            if win["focus"]:
                focus = win
        return {"windows": windows, "focus": focus}

    # ---------- video (blocco del salvaschermo) ----------
    def _poll_inhibitors(self):
        sm = "org.gnome.SessionManager"
        intro = QDBusInterface(sm, "/org/gnome/SessionManager", "org.freedesktop.DBus.Introspectable", self.bus)
        intro.setTimeout(300)
        args = intro.call("Introspect").arguments()
        if not args or not isinstance(args[0], str):
            # niente GNOME: proviamo l'interfaccia standard (KDE), che non dice chi blocca
            has = self._call("org.freedesktop.PowerManagement.Inhibit", "/org/freedesktop/PowerManagement/Inhibit",
                             "org.freedesktop.PowerManagement.Inhibit", "HasInhibit")
            self.state.update(video=bool(has), video_named=False, video_app="?" if has else None)
            return
        apps = []
        for node in re.findall(r'node name="(Inhibitor\d+)"', args[0]):
            inh = QDBusInterface(sm, f"/org/gnome/SessionManager/{node}", f"{sm}.Inhibitor", self.bus)
            inh.setTimeout(300)
            flags = inh.call("GetFlags").arguments()
            app = inh.call("GetAppId").arguments()
            flags = flags[0] if flags else 0
            app = (app[0] if app else "") or ""
            # 8 = blocca il salvaschermo per inattivita': e' quello che fanno i video
            if flags & 8 and not any(x in app.lower() for x in IGNORED_INHIBITORS):
                apps.append(os.path.basename(app) or "?")
        # "mutter" = un'app Wayland anonima: da sola non basta per dire che e' un video
        named = [a for a in apps if a != "mutter"]
        self.state["video"] = bool(apps)
        self.state["video_named"] = bool(named)
        self.state["video_app"] = (named or apps or [None])[0]

    # ---------- Non disturbare ----------
    def _poll_dnd(self):
        if self._dnd_proc is not None or self.state.get("source") == "gnome-helper":
            return  # l'estensione GNOME ce lo dice gia' (funziona anche in Flatpak)
        if not shutil.which("gsettings") or not self._service_registered("org.gnome.Shell"):
            # KDE e altri: la proprieta' Inhibited del servizio notifiche
            iface = QDBusInterface("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                                   "org.freedesktop.Notifications", self.bus)
            value = iface.property("Inhibited") if iface.isValid() else None
            self.state["dnd"] = bool(value)
            return
        proc = QProcess(self)
        self._dnd_proc = proc

        def done(*_):
            out = bytes(proc.readAllStandardOutput()).decode().strip()
            # GNOME: show-banners = false vuol dire "Non disturbare" attivo
            self.state["dnd"] = out == "false"
            self._dnd_proc = None
            proc.deleteLater()

        proc.finished.connect(done)
        proc.start("gsettings", ["get", "org.gnome.desktop.notifications", "show-banners"])
