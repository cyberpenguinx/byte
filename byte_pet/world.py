"""Il mondo di Byte: tutti gli schermi e i bordi delle finestre su cui puo' stare.

Le coordinate sono quelle native del desktop virtuale (tutti gli schermi insieme).
La posizione di Byte e' quella dei suoi piedi: (fx, fy), con fy = riga del "pavimento".
"""

import math
from dataclasses import dataclass


@dataclass
class Platform:
    left: int    # incluso
    right: int   # escluso
    y: int
    kind: str  # "screen" o "window"


class World:
    def __init__(self, screens, top_margin=120):
        self.top_margin = top_margin   # distanza minima dal bordo alto (barra di GNOME)
        self.screens = list(screens)   # QRect (area disponibile, senza pannelli)
        self.windows = []              # dict da DesktopWatcher, dal basso verso l'alto
        self._platforms = None

    def set_screens(self, screens):
        self.screens = list(screens)
        self._platforms = None

    def set_windows(self, windows):
        self.windows = list(windows)
        self._platforms = None

    # ---------- piattaforme ----------
    def platforms(self):
        if self._platforms is None:
            plats = [Platform(s.left(), s.left() + s.width(), s.bottom() + 1, "screen") for s in self.screens]
            for i, w in enumerate(self.windows):
                r = w["rect"]
                if w.get("fullscreen") or w.get("maximized") or r.width() < 160:
                    continue
                screen = self.screen_at(r.center().x(), r.top() + 1)
                # niente finestre attaccate al bordo alto: Byte finirebbe sotto la barra di GNOME
                if screen is None or r.top() < screen.top() + self.top_margin:
                    continue
                if self._edge_covered(r, self.windows[i + 1:]):
                    continue
                plats.append(Platform(r.left() + 8, r.left() + r.width() - 8, r.top(), "window"))
            self._platforms = plats
        return self._platforms

    @staticmethod
    def _edge_covered(rect, above):
        """Vero se le finestre sopra coprono piu' di meta' del bordo alto."""
        samples = [rect.left() + rect.width() * k // 6 for k in range(1, 6)]
        covered = sum(1 for x in samples if any(a["rect"].contains(x, rect.top() - 2) or
                                                 a["rect"].contains(x, rect.top() + 2) for a in above))
        return covered > len(samples) // 2

    def support(self, fx, fy, tol=3):
        """Il pavimento sotto i piedi, se c'e'."""
        best = None
        for p in self.platforms():
            if p.left <= fx < p.right and abs(p.y - fy) <= tol:
                if best is None or p.y < best.y:
                    best = p
        return best

    def landing(self, fx, y_from, y_to):
        """Prima piattaforma incontrata cadendo da y_from a y_to."""
        best = None
        for p in self.platforms():
            if p.left <= fx < p.right and y_from <= p.y <= y_to:
                if best is None or p.y < best.y:
                    best = p
        return best

    def climbable(self, fx, fy, reach_x, reach_y):
        """Bordi di finestre poco sopra Byte, raggiungibili con un salto."""
        out = []
        for p in self.platforms():
            if p.kind != "window" or not (fy - reach_y <= p.y < fy - 20):
                continue
            target = min(max(fx, p.left + 20), p.right - 20)
            if abs(target - fx) <= reach_x:
                out.append((p, target))
        return out

    # ---------- schermi ----------
    def screen_at(self, x, y):
        for s in self.screens:
            if s.contains(math.floor(x), math.floor(y)):
                return s
        return None

    def inside(self, fx, fy):
        return self.screen_at(fx, fy - 1) is not None

    def other_screens(self, current):
        return [s for s in self.screens if s != current]
