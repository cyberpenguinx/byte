"""Chi guarda il desktop per Byte, a seconda del sistema.

  Linux    desktop.py (estensione GNOME, script KWin, X11, D-Bus)
  Windows  watch_windows.py (API di Windows via ctypes, nessuna libreria in piu')
  macOS    watch_mac.py (Quartz e AppKit via pyobjc)

Tutti riempiono lo stesso `state`:
  source         da dove arrivano le informazioni ("gnome-helper", "kwin", "x11", "windows", "macos", "none")
  windows        finestre visibili, dalla piu' in basso alla piu' in alto:
                 {"rect", "app", "fullscreen", "maximized", "focus", "monitor"}
  focus          la finestra in primo piano (una di quelle sopra) o None
  media_playing  i player che stanno suonando (solo Linux, MPRIS)
  media_known    se sappiamo davvero cosa sta suonando
  dnd            «Non disturbare»
  idle           secondi senza toccare mouse e tastiera (None se non si sa)
  locked         schermo bloccato
Byte guarda solo nomi delle app e posizioni: mai titoli delle finestre, testo, tasti o schermate.
"""

import sys

from PySide6.QtCore import QObject, QTimer

from .i18n import _


def empty_state(source="none"):
    return {"source": source, "windows": [], "focus": None, "video": False, "video_app": None,
            "video_named": False, "dnd": False, "idle": None, "locked": False,
            "media_playing": [], "media_known": False}


class NativeWatcher(QObject):
    """Base per Windows e macOS: chiede `snapshot()` una volta al secondo."""

    source = "none"

    def __init__(self, screens_fn, parent=None):
        super().__init__(parent)
        self.screens_fn = screens_fn
        self.state = empty_state(self.source)
        self.error = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(1000)
        self.poll()

    def poll(self):
        try:
            self.state.update(self.snapshot())
            self.state["source"] = self.source
            self.error = None
        except Exception as e:  # un'occhiata andata male non deve fermare Byte
            self.error = str(e)
            self.state.update(source="none", windows=[], focus=None)

    def snapshot(self):
        return {}

    def screen_for(self, rect):
        """Lo schermo (come lo vede Byte) che contiene il centro della finestra."""
        c = rect.center()
        return next((s for s in self.screens_fn() if s.contains(c)), None)

    def shutdown(self):
        self.timer.stop()


class NoWatcher(NativeWatcher):
    """Quando non c'e' modo di guardare il desktop: Byte funziona lo stesso, ma non sa che app usi."""

    def __init__(self, screens_fn, parent=None, why=""):
        self.why = why
        super().__init__(screens_fn, parent)


def make_watcher(screens_fn, parent=None):
    if sys.platform == "win32":
        from .watch_windows import WindowsWatcher
        return WindowsWatcher(screens_fn, parent)
    if sys.platform == "darwin":
        try:
            from .watch_mac import MacWatcher
        except ImportError:
            return NoWatcher(screens_fn, parent, why=_("manca pyobjc: pip install pyobjc-framework-Quartz"))
        return MacWatcher(screens_fn, parent)
    from .desktop import DesktopWatcher
    return DesktopWatcher(screens_fn, parent)
