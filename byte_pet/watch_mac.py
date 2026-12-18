"""macOS: app in primo piano, finestre, inattivita' e schermo bloccato.

Usa Quartz e AppKit tramite pyobjc (pip install pyobjc-framework-Quartz, gia' tra le dipendenze su macOS).
Byte legge il nome dell'app e la posizione delle finestre, che non richiedono permessi speciali:
mai i titoli delle finestre (quelli richiederebbero «Registrazione dello schermo»).
Le coordinate sono punti con l'origine in alto a sinistra dello schermo principale, come in Qt.
"""

import os

import Quartz
from AppKit import NSWorkspace
from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication

from .watchers import NativeWatcher

ANY_INPUT = getattr(Quartz, "kCGAnyInputEventType", 0xFFFFFFFF)


class MacWatcher(NativeWatcher):
    source = "macos"

    def snapshot(self):
        me = os.getpid()
        front = NSWorkspace.sharedWorkspace().frontmostApplication()
        front_pid = int(front.processIdentifier()) if front is not None else None
        front_name = str(front.localizedName() or "") if front is not None else ""
        options = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
        infos = Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID) or []
        full_screens = [s.geometry() for s in QGuiApplication.screens()]

        found, focus = [], None  # dall'alto in basso
        for w in infos:
            if int(w.get("kCGWindowLayer", 0)) != 0:  # barre, Dock, menu...
                continue
            pid = int(w.get("kCGWindowOwnerPID", 0))
            if pid == me or float(w.get("kCGWindowAlpha", 1.0)) == 0:
                continue
            b = w.get("kCGWindowBounds") or {}
            rect = QRect(int(b.get("X", 0)), int(b.get("Y", 0)), int(b.get("Width", 0)), int(b.get("Height", 0)))
            if rect.width() < 50 or rect.height() < 50:
                continue
            name = str(w.get("kCGWindowOwnerName") or "").lower()
            screen = self.screen_for(rect)
            full = next((s for s in full_screens if s.contains(rect.center())), None)
            win = {
                "rect": rect,
                "app": name,
                "fullscreen": full is not None and rect.contains(full),
                # su macOS non c'e' "massimizzata": conta se occupa quasi tutto lo schermo
                "maximized": screen is not None and rect.width() * rect.height() >= 0.9 * screen.width() * screen.height(),
                "focus": False,
                "monitor": screen,
            }
            if focus is None and pid == front_pid:
                win["focus"] = True
                focus = win
            found.append(win)
        found.reverse()  # Byte le vuole dal basso verso l'alto
        if focus is None and front_name:
            # app in primo piano senza finestre (es. il Finder sulla scrivania)
            focus = {"rect": QRect(), "app": front_name.lower(), "fullscreen": False, "maximized": False,
                     "focus": True, "monitor": None}

        idle = Quartz.CGEventSourceSecondsSinceLastEventType(Quartz.kCGEventSourceStateCombinedSessionState,
                                                             ANY_INPUT)
        session = Quartz.CGSessionCopyCurrentDictionary() or {}
        locked = bool(session.get("CGSSessionScreenIsLocked", False))
        return {"windows": found, "focus": focus, "idle": float(idle), "locked": locked,
                "media_known": False, "dnd": False}
