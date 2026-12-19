"""Il cervello di Byte: sceglie cosa fare e impara dalle tue reazioni.

Tutto resta in locale, in un file JSON leggibile:
  ~/.local/share/byte/memory.json
Byte salva solo contatori e pesi, mai cosa scrivi o cosa guardi.
"""

import json
import math
import random
import time
from pathlib import Path

from .config import data_dir
from .i18n import _

ACTIONS = ["walk", "idle", "slide", "wave", "look", "climb", "travel"]
CALM_ACTIONS = ["idle", "look", "walk"]
LEARNING_RATE = 0.25
MIN_WEIGHT, MAX_WEIGHT = 0.2, 5.0


def _fresh_memory():
    return {
        "version": 1,
        "born": time.time(),
        "weights": {a: 1.0 for a in ACTIONS},
        "pets": 0,
        "drags": 0,
        "naps": 0,
        # quante volte hai interagito con Byte in ciascuna ora del giorno
        "hours": [0] * 24,
        # tratti che cambiano piano piano (0..1)
        "traits": {"affetto": 0.3, "energia": 0.5},
        # minuti passati su ciascuna app (solo il nome dell'app, mai il contenuto)
        "apps": {},
        # volte che ti ha accolto al ritorno
        "returns": 0,
    }


class Brain:
    def __init__(self, path=None):
        self.path = Path(path) if path else data_dir() / "memory.json"
        self.mem = self._load()
        self.energy = 100.0  # si scarica da sveglio, si ricarica dormendo
        self.last_action = None
        self.last_action_time = 0.0
        self._judged = False

    # ---------- persistenza ----------
    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            fresh = _fresh_memory()
            fresh.update(data)
            for a in ACTIONS:
                fresh["weights"].setdefault(a, 1.0)
            return fresh
        except (FileNotFoundError, json.JSONDecodeError):
            return _fresh_memory()

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.mem, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def forget(self):
        self.mem = _fresh_memory()
        self.save()

    # ---------- decisioni ----------
    def choose_action(self, allowed=None):
        """Sceglie un'azione con probabilita' proporzionale ai pesi appresi."""
        allowed = [a for a in (allowed or ACTIONS) if a in ACTIONS]
        w = self.mem["weights"]
        # se e' un'ora in cui di solito ci sei, Byte e' piu' vivace
        if self.is_your_usual_hour():
            w = dict(w, walk=w["walk"] * 1.5, wave=w["wave"] * 1.5)
        action = random.choices(allowed, weights=[w[a] for a in allowed])[0]
        self.last_action = action
        self.last_action_time = time.time()
        self._judged = False
        return action

    def should_sleep(self):
        hour = time.localtime().tm_hour
        tired = self.energy < 20
        night = hour >= 23 or hour < 6
        return tired or (night and random.random() < 0.15)

    def tick(self, dt, sleeping):
        """Aggiorna l'energia; dt in secondi."""
        if sleeping:
            self.energy = min(100.0, self.energy + dt * 2.0)
        else:
            drain = 0.08 * (1.5 - self.mem["traits"]["energia"])
            self.energy = max(0.0, self.energy - dt * drain)

    # ---------- apprendimento ----------
    def _reinforce(self, delta):
        """Premia o punisce l'azione fatta negli ultimi secondi."""
        # una sola ricompensa/punizione per azione, cosi' dieci click di fila non contano dieci volte
        if self.last_action and not self._judged and time.time() - self.last_action_time < 8:
            self._judged = True
            w = self.mem["weights"]
            a = self.last_action
            w[a] = max(MIN_WEIGHT, min(MAX_WEIGHT, w[a] + delta))

    def _note_presence(self):
        self.mem["hours"][time.localtime().tm_hour] += 1

    def on_pet(self):
        self.mem["pets"] += 1
        self._note_presence()
        self._reinforce(+LEARNING_RATE)
        t = self.mem["traits"]
        t["affetto"] = min(1.0, t["affetto"] + 0.01)
        t["energia"] = min(1.0, t["energia"] + 0.005)
        self.save()

    def on_drag(self):
        self.mem["drags"] += 1
        self._note_presence()
        self._reinforce(-LEARNING_RATE)
        self.save()

    def on_app_minute(self, app):
        apps = self.mem["apps"]
        apps[app] = apps.get(app, 0) + 1
        if len(apps) > 40:  # tiene solo le app piu' usate
            for name in sorted(apps, key=apps.get)[: len(apps) - 40]:
                del apps[name]

    def on_return(self, minutes_away):
        self.mem["returns"] += 1
        t = self.mem["traits"]
        t["affetto"] = min(1.0, t["affetto"] + (0.01 if minutes_away > 30 else 0.003))
        self.save()

    def on_nap(self):
        self.mem["naps"] += 1
        self.save()

    # ---------- abitudini ----------
    def is_your_usual_hour(self):
        hours = self.mem["hours"]
        total = sum(hours)
        if total < 10:
            return False
        return hours[time.localtime().tm_hour] > total / 24 * 1.5

    def favourite_action(self):
        w = self.mem["weights"]
        return max(w, key=w.get)

    def days_together(self):
        return max(1, math.ceil((time.time() - self.mem["born"]) / 86400))

    def mood_line(self):
        aff = self.mem["traits"]["affetto"]
        if self.energy < 25:
            return _("Che sonno...")
        if aff > 0.7:
            return _("Sei il mio umano preferito!")
        if aff > 0.45:
            return _("Mi piace stare qui con te.")
        return _(random.choice(["Ciao!", "Che fai?", "Pinguino al lavoro.", "*waddle waddle*"]))

    def summary(self):
        m = self.mem
        names = {"walk": _("camminare"), "idle": _("stare fermo"), "slide": _("scivolare sulla pancia"),
                 "wave": _("salutarti"), "look": _("guardarsi intorno"),
                 "climb": _("arrampicarsi sulle finestre"), "travel": _("cambiare schermo")}
        hours = m["hours"]
        best_hour = max(range(24), key=lambda h: hours[h]) if sum(hours) else None
        lines = [
            _("Ci conosciamo da oggi!") if self.days_together() == 1
            else _("Stiamo insieme da {n} giorni.", n=self.days_together()),
            _("Coccole ricevute: {n}", n=m['pets']),
            _("Volte che l'hai spostato: {n}", n=m['drags']),
            _("Pisolini fatti: {n}", n=m['naps']),
            _("Volte che ti ha accolto al ritorno: {n}", n=m['returns']),
            _("Cosa ama fare di più: {what}", what=names[self.favourite_action()]),
            _("Affetto: {a}   Energia di carattere: {e}", a=f"{m['traits']['affetto']:.0%}",
              e=f"{m['traits']['energia']:.0%}"),
        ]
        if best_hour is not None:
            lines.append(_("Di solito ci sei verso le {h}:00", h=best_hour))
        if m["apps"]:
            top = sorted(m["apps"].items(), key=lambda kv: -kv[1])[:3]
            lines.append(_("App che usi di più: {apps}", apps=", ".join(f"{a} ({mins} min)" for a, mins in top)))
        lines.append("")
        lines.append(_("Pesi dei comportamenti (si alzano con le coccole):"))
        for a in ACTIONS:
            lines.append(f"  {names[a]}: {m['weights'][a]:.2f}")
        lines.append("")
        lines.append(_("File di memoria: {path}", path=self.path))
        return "\n".join(lines)
