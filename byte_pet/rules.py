"""Le regole di Byte: «quando succede X, se Y, allora fai Z».

Come la redstone: pochi pezzi semplici (ingressi, condizioni, uscite, contatori,
attese e regole che ne accendono altre) che combinati fanno quasi tutto.

Le regole stanno in ~/.config/byte/regole.toml, che Byte rilegge appena lo salvi.
Esempio:

    [[regola]]
    nome = "Si lavora"
    quando = "app"
    app = "code"
    se = { ore = "9-18", giorni = "lun-ven" }
    allora = [
      { dici = "Si lavora! Ti tengo il tempo." },
      { timer = "50 min", etichetta = "pausa" },
    ]

Si possono scrivere anche in inglese ([[rule]], when, if, then, say...): vedi EN_KEYS.

Sicurezza: le azioni «comando» girano solo dopo che le hai approvate una per una
(Byte te le mostra e ricorda cosa hai approvato), e solo se il file delle regole e'
tuo e nessun altro puo' modificarlo.
"""

import datetime
import hashlib
import json
import os
import re
import stat
import subprocess
import time
import tomllib
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from .assistant import parse_duration
from .config import config_dir, data_dir
from .i18n import _, is_english
from .system import battery, open_target, shell_command

TRIGGERS = {
    "avvio": "quando Byte si accende",
    "ora": "ogni giorno a un'ora precisa (alle = \"13:00\")",
    "ogni": "ogni N minuti (minuti = 30)",
    "app": "quando passi a un'app (app = \"firefox\" o categoria = \"code\")",
    "lasci_app": "quando lasci un'app",
    "riproduzione_inizia": "quando parte un video o la musica",
    "riproduzione_finisce": "quando il video o la musica si fermano",
    "non_disturbare_attivo": "quando accendi «Non disturbare»",
    "non_disturbare_spento": "quando spegni «Non disturbare»",
    "vai_via": "quando non tocchi il PC per 5 minuti o blocchi lo schermo",
    "torni": "quando torni (dopo_minuti = 30 per contare solo le assenze lunghe)",
    "click": "quando accarezzi Byte",
    "frase": "quando scrivi una frase a Byte (frasi = [\"buongiorno\"] o parole = [\"caffè\"])",
    "timer_scaduto": "quando scade un timer o un promemoria (etichetta = \"pasta\")",
    "file_nuovo": "quando compare un file in una cartella (cartella = \"~/Scaricati\", estensione = \".pdf\")",
    "batteria_bassa": "quando la batteria scende sotto una soglia (sotto = 20)",
    "carica_collegata": "quando attacchi il caricatore",
    "carica_scollegata": "quando stacchi il caricatore",
    "contatore": "quando un contatore arriva a un valore (contatore = \"caffè\", arriva_a = 3)",
    "manuale": "solo dal menu Regole o da un'altra regola (esegui_regola)",
}

ACTIONS = {
    "dici": "Byte dice una frase (secondi = 4)",
    "salta": "salta N volte",
    "festa": "cuoricini e salti di gioia",
    "dormi": "si mette a dormire",
    "sveglia": "si sveglia",
    "vai_schermo": "va su un altro schermo",
    "accessorio": "si mette un accessorio (\"corona\", \"none\" per toglierlo, slot = \"head\")",
    "skin": "cambia personaggio",
    "suono": "suona (true per il suono della sveglia, o il percorso di un file)",
    "notifica": "notifica di sistema",
    "timer": "fa partire un timer (\"10 min\", etichetta = \"pasta\")",
    "apri": "apre un sito, un file o una cartella",
    "comando": "esegue un comando (va approvato; dici_risultato = true per fartelo dire)",
    "contatore": "cambia un contatore (aggiungi = 1, oppure imposta = 0)",
    "aspetta": "aspetta N secondi prima delle azioni dopo (\"5 min\" va bene)",
    "esegui_regola": "accende un'altra regola per nome",
}

DAYS = {"lun": 0, "mar": 1, "mer": 2, "gio": 3, "ven": 4, "sab": 5, "dom": 6,
        "mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}

# Le regole in inglese: ogni parola inglese diventa quella italiana prima di leggere la regola.
EN_KEYS = {
    "name": "nome", "when": "quando", "if": "se", "then": "allora", "enabled": "attiva",
    "at": "alle", "minutes": "minuti", "category": "categoria", "after_minutes": "dopo_minuti",
    "phrases": "frasi", "words": "parole", "label": "etichetta", "folder": "cartella",
    "extension": "estensione", "below": "sotto", "counter": "contatore", "reaches": "arriva_a",
    "hours": "ore", "days": "giorni", "do_not_disturb": "non_disturbare", "dnd": "non_disturbare",
    "charging": "in_carica",
    "say": "dici", "seconds": "secondi", "jump": "salta", "party": "festa", "sleep": "dormi", "wake": "sveglia",
    "other_screen": "vai_schermo", "accessory": "accessorio", "sound": "suono", "notify": "notifica",
    "title": "titolo", "open": "apri", "command": "comando", "say_result": "dici_risultato", "add": "aggiungi",
    "set": "imposta", "wait": "aspetta", "run_rule": "esegui_regola",
}
EN_TRIGGERS = {
    "start": "avvio", "time": "ora", "every": "ogni", "leave_app": "lasci_app",
    "playback_start": "riproduzione_inizia", "playback_stop": "riproduzione_finisce",
    "dnd_on": "non_disturbare_attivo", "dnd_off": "non_disturbare_spento", "away": "vai_via", "back": "torni",
    "phrase": "frase", "timer_done": "timer_scaduto", "new_file": "file_nuovo", "battery_low": "batteria_bassa",
    "charger_connected": "carica_collegata", "charger_disconnected": "carica_scollegata", "counter": "contatore",
    "manual": "manuale",
}
IT_TRIGGERS = {v: k for k, v in EN_TRIGGERS.items()}
EN_PLACEHOLDERS = {"time": "ora", "date": "data", "label": "etichetta", "minutes": "minuti",
                   "battery": "batteria", "text": "testo"}


def _from_english(d):
    """Traduce le chiavi inglesi di una tabella (e delle sue sotto-tabelle se/allora)."""
    if not isinstance(d, dict):
        return d
    out = {}
    for k, v in d.items():
        out[EN_KEYS.get(k, k)] = v
    if isinstance(out.get("quando"), str):
        out["quando"] = EN_TRIGGERS.get(out["quando"], out["quando"])
    if isinstance(out.get("se"), dict):
        out["se"] = _from_english(out["se"])
    if isinstance(out.get("allora"), list):
        out["allora"] = [_from_english(a) for a in out["allora"]]
    elif isinstance(out.get("allora"), dict):
        out["allora"] = _from_english(out["allora"])
    return out


def trigger_names():
    """I nomi degli ingressi nella lingua scelta (per i messaggi di errore)."""
    return [IT_TRIGGERS.get(t, t) for t in TRIGGERS] if is_english() else list(TRIGGERS)


def action_names():
    if is_english():
        back = {v: k for k, v in EN_KEYS.items()}
        return [back.get(a, a) for a in ACTIONS]
    return list(ACTIONS)
MAX_CHAIN = 10            # quante regole si possono accendere a catena
MAX_FIRES_PER_MINUTE = 60  # protezione dai circuiti che si accendono da soli all'infinito
COMMAND_TIMEOUT = 60

EXAMPLE = '''# Le regole di Byte: «quando succede X, se Y, allora fai Z».
# Salva il file e Byte lo rilegge da solo. Elenco completo: README, sezione «Regole».
#
# quando = avvio, ora, ogni, app, lasci_app, riproduzione_inizia, riproduzione_finisce,
#          non_disturbare_attivo, non_disturbare_spento, vai_via, torni, click, frase,
#          timer_scaduto, file_nuovo, batteria_bassa, carica_collegata, carica_scollegata,
#          contatore, manuale
# se     = { ore = "9-18", giorni = "lun-ven", app = "firefox", contatore = "caffè >= 3",
#            non_disturbare = false }
# allora = dici, salta, festa, dormi, sveglia, vai_schermo, accessorio, skin, suono, notifica,
#          timer, apri, comando, contatore, aspetta, esegui_regola
#
# Nelle frasi puoi usare {ora}, {data}, {app}, {file}, {etichetta}, {minuti}, {batteria}
# e {contatore:nome}.

[[regola]]
nome = "Buongiorno"
quando = "frase"
frasi = ["buongiorno", "ciao byte"]
allora = [
  { festa = true },
  { dici = "Buongiorno! Sono le {ora}. Oggi ti ho già visto {contatore:saluti} volte." },
  { contatore = "saluti", aggiungi = 1 },
]

[[regola]]
nome = "Pausa pranzo"
quando = "ora"
alle = "13:00"
se = { giorni = "lun-ven" }
allora = [
  { salta = 3 },
  { dici = "È l'una: pausa pranzo!", secondi = 8 },
]

[[regola]]
nome = "Caffè"
quando = "frase"
parole = ["caffè", "caffe"]
allora = [
  { contatore = "caffè", aggiungi = 1 },
  { dici = "Caffè numero {contatore:caffè} di oggi. Segnato!" },
]

[[regola]]
nome = "Troppi caffè"
quando = "contatore"
contatore = "caffè"
arriva_a = 4
allora = [ { dici = "Quattro caffè?! Basta così, prendi dell'acqua 💧", secondi = 6 } ]

[[regola]]
nome = "Azzera i caffè a mezzanotte"
quando = "ora"
alle = "00:00"
allora = [ { contatore = "caffè", imposta = 0 } ]

[[regola]]
nome = "Batteria"
quando = "batteria_bassa"
sotto = 15
allora = [
  { salta = 2 },
  { dici = "Ho fame! Batteria al {batteria}%: attacca il caricatore!", secondi = 8 },
]

# Un esempio con un comando (va approvato la prima volta che lo salvi).
# Togli i # davanti alle righe per provarlo.
#
# [[regola]]
# nome = "Spazio libero"
# quando = "frase"
# frasi = ["quanto spazio ho"]
# allora = [ { comando = "df -h --output=avail / | tail -1", dici_risultato = true } ]
'''


EXAMPLE_EN = '''# Byte's rules: "when X happens, if Y, then do Z".
# Save the file and Byte reloads it by itself. Full list: README, "Rules" section.
#
# when = start, time, every, app, leave_app, playback_start, playback_stop, dnd_on, dnd_off,
#        away, back, click, phrase, timer_done, new_file, battery_low, charger_connected,
#        charger_disconnected, counter, manual
# if   = { hours = "9-18", days = "mon-fri", app = "firefox", counter = "coffee >= 3", dnd = false }
# then = say, jump, party, sleep, wake, other_screen, accessory, skin, sound, notify,
#        timer, open, command, counter, wait, run_rule
#
# In phrases you can use {time}, {date}, {app}, {file}, {label}, {minutes}, {battery}
# and {counter:name}.

[[rule]]
name = "Good morning"
when = "phrase"
phrases = ["good morning", "hi byte"]
then = [
  { party = true },
  { say = "Good morning! It's {time}. I've seen you {counter:greetings} times today." },
  { counter = "greetings", add = 1 },
]

[[rule]]
name = "Lunch break"
when = "time"
at = "13:00"
if = { days = "mon-fri" }
then = [
  { jump = 3 },
  { say = "It's one o'clock: lunch break!", seconds = 8 },
]

[[rule]]
name = "Coffee"
when = "phrase"
words = ["coffee"]
then = [
  { counter = "coffee", add = 1 },
  { say = "Coffee number {counter:coffee} today. Noted!" },
]

[[rule]]
name = "Too much coffee"
when = "counter"
counter = "coffee"
reaches = 4
then = [ { say = "Four coffees?! That's enough, have some water 💧", seconds = 6 } ]

[[rule]]
name = "Reset coffees at midnight"
when = "time"
at = "00:00"
then = [ { counter = "coffee", set = 0 } ]

[[rule]]
name = "Battery"
when = "battery_low"
below = 15
then = [
  { jump = 2 },
  { say = "I'm hungry! Battery at {battery}%: plug in the charger!", seconds = 8 },
]

# An example with a command (you approve it the first time you save it).
# Remove the # in front of the lines to try it.
#
# [[rule]]
# name = "Free space"
# when = "phrase"
# phrases = ["how much space do i have"]
# then = [ { command = "df -h --output=avail / | tail -1", say_result = true } ]
'''


def rules_file(folder=None):
    """regole.toml (o rules.toml, se lo hai gia' o se Byte parla inglese)."""
    folder = Path(folder) if folder else config_dir()
    for name in ("regole.toml", "rules.toml"):
        if (folder / name).exists():
            return folder / name
    return folder / ("rules.toml" if is_english() else "regole.toml")


def _state_file():
    return data_dir() / "regole_stato.json"


def normalize(text):
    text = (text or "").lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def _parse_days(spec):
    """'lun-ven', 'sab,dom', ['lun', 'mer'] -> insieme di numeri 0..6."""
    if isinstance(spec, list):
        parts = spec
    else:
        parts = [p.strip() for p in str(spec).split(",")]
    days = set()
    for part in parts:
        part = str(part).strip().lower()
        if "-" in part:
            a, b = [x.strip()[:3] for x in part.split("-", 1)]
            if a not in DAYS or b not in DAYS:
                raise ValueError(_("giorni: non capisco «{part}» (usa lun, mar, mer, gio, ven, sab, dom)", part=part))
            i = DAYS[a]
            while True:
                days.add(i)
                if i == DAYS[b]:
                    break
                i = (i + 1) % 7
        elif part:
            part = part[:3]
            if part not in DAYS:
                raise ValueError(_("giorni: non capisco «{part}» (usa lun, mar, mer, gio, ven, sab, dom)", part=part))
            days.add(DAYS[part])
    return days


def _parse_clock(text):
    m = re.fullmatch(r"\s*(\d{1,2})(?:[:.](\d{2}))?\s*", str(text))
    if not m or int(m.group(1)) > 24 or int(m.group(2) or 0) > 59:
        raise ValueError(_("orario non valido: «{text}» (usa per esempio \"13:00\")", text=text))
    return int(m.group(1)) * 60 + int(m.group(2) or 0)


def _parse_hours(spec):
    """'9-18' o '9:30-18:00' -> (minuto inizio, minuto fine)."""
    if "-" not in str(spec):
        raise ValueError(_("ore: scrivi un intervallo come \"9-18\", non «{spec}»", spec=spec))
    a, b = str(spec).split("-", 1)
    return _parse_clock(a), _parse_clock(b)


_COND_RE = re.compile(r"^\s*(.+?)\s*(>=|<=|==|!=|>|<|=)\s*(-?\d+)\s*$")


def _parse_counter_cond(spec):
    m = _COND_RE.match(str(spec))
    if not m:
        raise ValueError(_("contatore: scrivi per esempio \"caffè >= 3\", non «{spec}»", spec=spec))
    op = "==" if m.group(2) == "=" else m.group(2)
    return m.group(1), op, int(m.group(3))


def _compare(a, op, b):
    return {">=": a >= b, "<=": a <= b, "==": a == b, "!=": a != b, ">": a > b, "<": a < b}[op]


def _seconds(value):
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if re.fullmatch(r"\d+(\.\d+)?", text):
        return float(text)
    secs, _rest = parse_duration(text)
    if not secs:
        raise ValueError(_("durata non valida: «{value}» (usa per esempio 30, \"10 min\" o \"1 ora\")", value=value))
    return float(secs)


def _expand(path):
    return Path(os.path.expanduser(str(path)))


class Rule:
    def __init__(self, data, index):
        data = _from_english(data)
        self.raw = data
        self.name = str(data.get("nome") or _("regola {n}", n=index + 1))
        self.trigger = data.get("quando")
        if self.trigger not in TRIGGERS:
            raise ValueError(_("«{name}»: quando = \"{t}\" non esiste. Scegli tra: {names}",
                               name=self.name, t=self.trigger, names=", ".join(trigger_names())))
        self.enabled = data.get("attiva", True)
        self.cond = data.get("se", {}) or {}
        if not isinstance(self.cond, dict):
            raise ValueError(_("«{name}»: «se» deve essere una tabella, es. se = {{ ore = \"9-18\" }}",
                               name=self.name))
        self.actions = data.get("allora", [])
        if isinstance(self.actions, dict):
            self.actions = [self.actions]
        if not isinstance(self.actions, list) or not self.actions:
            raise ValueError(_("«{name}»: manca «allora» (cosa deve fare Byte)", name=self.name))
        for a in self.actions:
            if not isinstance(a, dict) or not any(k in ACTIONS for k in a):
                raise ValueError(_("«{name}»: azione non valida {a}. Azioni: {names}",
                                   name=self.name, a=repr(a), names=", ".join(action_names())))
        self._check()

    def _check(self):
        """Controlla subito i valori, cosi' gli errori si vedono quando salvi il file."""
        d, c = self.raw, self.cond
        try:
            if self.trigger == "ora":
                self.at = _parse_clock(d["alle"])
            if self.trigger == "ogni":
                self.every = float(d["minuti"]) * 60
                if self.every < 60:
                    raise ValueError(_("minuti deve essere almeno 1"))
            if self.trigger == "file_nuovo":
                d["cartella"]
            if self.trigger == "contatore":
                d["contatore"], int(d["arriva_a"])
            if self.trigger == "frase" and not (d.get("frasi") or d.get("parole")):
                raise ValueError(_("scrivi frasi = [...] oppure parole = [...]"))
            if "ore" in c:
                self.hours = _parse_hours(c["ore"])
            if "giorni" in c:
                self.days = _parse_days(c["giorni"])
            if "contatore" in c:
                conds = c["contatore"] if isinstance(c["contatore"], list) else [c["contatore"]]
                self.counter_conds = [_parse_counter_cond(x) for x in conds]
            for a in self.actions:
                if "timer" in a:
                    _seconds(a["timer"])
                if "aspetta" in a:
                    _seconds(a["aspetta"])
        except KeyError as e:
            key, t = e.args[0], self.trigger
            if is_english():
                key = {v: k for k, v in EN_KEYS.items()}.get(key, key)
                t = IT_TRIGGERS.get(t, t)
            raise ValueError(_("«{name}»: con quando = \"{t}\" serve anche {key} = ...",
                               name=self.name, t=t, key=key)) from None
        except ValueError as e:
            raise ValueError(f"«{self.name}»: {e}") from None

    def commands(self):
        return [str(a["comando"]) for a in self.actions if "comando" in a]

    def matches(self, event):
        d = self.raw
        t = self.trigger
        if t in ("app", "lasci_app"):
            return _app_matches(event.get("app"), d.get("app"), d.get("categoria"), event.get("categoria"))
        if t in ("riproduzione_inizia", "riproduzione_finisce") and d.get("app"):
            return _app_matches(event.get("app"), d.get("app"), None, None)
        if t == "torni":
            return event.get("minuti", 0) >= float(d.get("dopo_minuti", 0))
        if t == "frase":
            text = normalize(event.get("testo"))
            if any(normalize(f) == text for f in d.get("frasi", [])):
                return True
            words = set(text.split())
            return any(normalize(w) in words or (" " in normalize(w) and normalize(w) in text)
                       for w in d.get("parole", []))
        if t == "timer_scaduto" and d.get("etichetta"):
            return normalize(d["etichetta"]) == normalize(event.get("etichetta"))
        if t == "file_nuovo":
            ext = d.get("estensione")
            if ext and not str(event.get("file", "")).lower().endswith(str(ext).lower()):
                return False
            return _expand(d["cartella"]) == event.get("cartella")
        if t == "batteria_bassa":
            return event.get("soglia") == int(d.get("sotto", 20))
        if t == "contatore":
            return (event.get("contatore") == str(d["contatore"])
                    and event.get("valore") == int(d["arriva_a"]))
        if t == "ora":
            return event.get("minuto") == self.at
        if t == "ogni":
            return event.get("regola") == self.name
        return True

    def conditions_ok(self, ctx):
        now = ctx["now"]
        if hasattr(self, "days") and now.weekday() not in self.days:
            return False
        if hasattr(self, "hours"):
            m = now.hour * 60 + now.minute
            a, b = self.hours
            inside = a <= m < b if a <= b else (m >= a or m < b)  # "22-6" passa la mezzanotte
            if not inside:
                return False
        c = self.cond
        if "app" in c and not _app_matches(ctx.get("app"), c["app"], None, None):
            return False
        if "categoria" in c and ctx.get("categoria") != c["categoria"]:
            return False
        if "non_disturbare" in c and bool(ctx.get("dnd")) != bool(c["non_disturbare"]):
            return False
        if "in_carica" in c and ctx.get("charging") is not None and bool(ctx["charging"]) != bool(c["in_carica"]):
            return False
        for name, op, value in getattr(self, "counter_conds", []):
            if not _compare(ctx["counters"].get(name, 0), op, value):
                return False
        return True


def _app_matches(app, want, want_cat, cat):
    if want_cat and cat != want_cat:
        return False
    if want:
        wants = want if isinstance(want, list) else [want]
        return bool(app) and any(str(w).lower() in app.lower() for w in wants)
    return True


class Rules(QObject):
    """Il motore: legge il file, ascolta gli eventi e accende le regole.

    `pet` e' Byte: il motore usa i suoi metodi per le azioni (dire, saltare...).
    """

    message = Signal(str)          # Byte deve dire qualcosa all'utente (errori nel file...)
    approve_commands = Signal(list)  # nuovi comandi da approvare

    def __init__(self, pet, path=None, state_path=None, parent=None):
        super().__init__(parent)
        self.pet = pet
        self.path = Path(path) if path else rules_file()
        self.state_path = Path(state_path) if state_path else _state_file()
        self.rules = []
        self.error = None
        self.log = []              # ultime regole scattate: (ora, nome)
        self._mtime = None
        self._fires = []
        self._last_minute = None
        self._every_last = {}
        self._folders = {}         # cartella -> nomi dei file gia' visti
        self._battery_low_sent = set()
        self._charging = None
        self._prev = {}
        self._asked_hash = None
        self._started = False
        self._warned_at = 0.0
        self._load_state()
        self.reload(quiet=True)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1000)
        self._ticks = 0

    # ---------- stato salvato: contatori e comandi approvati ----------
    def _load_state(self):
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        self.counters = {str(k): int(v) for k, v in data.get("contatori", {}).items()}
        self.approved = set(data.get("comandi_approvati", []))

    def save_state(self):
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"contatori": self.counters, "comandi_approvati": sorted(self.approved)},
                                  ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.state_path)

    # ---------- il file delle regole ----------
    def ensure_file(self):
        """Crea il file con gli esempi, se non c'e' ancora."""
        if not self.path.exists():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(EXAMPLE_EN if is_english() else EXAMPLE, encoding="utf-8")
            os.chmod(self.path, 0o600)
        return self.path

    def reload(self, quiet=False):
        try:
            st = self.path.stat()
        except FileNotFoundError:
            self.rules, self.error, self._mtime = [], None, None
            return
        self._mtime = st.st_mtime
        try:
            data = tomllib.loads(self.path.read_text(encoding="utf-8"))
            raw = data.get("regola", [])
            raw_en = data.get("rule", [])
            if not isinstance(raw, list) or not isinstance(raw_en, list):
                raise ValueError(_("scrivi ogni regola sotto [[regola]]"))
            raw = raw + raw_en
            rules = [Rule(r, i) for i, r in enumerate(raw)]
        except tomllib.TOMLDecodeError as e:
            self.error = _("errore di scrittura nel file: {e}", e=e)
        except (ValueError, TypeError) as e:
            self.error = str(e)
        else:
            self.error = None
            self.rules = rules
            self._folders = {}
            self._every_last = {r.name: time.time() for r in rules if r.trigger == "ogni"}
            self._check_commands()
            if not quiet:
                n = sum(r.enabled for r in rules)
                self.message.emit(_("Regole aggiornate: {n} attive.", n=n))
            return
        if not quiet:
            self.message.emit(_("Non capisco le regole: {e}", e=self.error))

    def file_is_safe(self):
        """I comandi girano solo se il file e' tuo e nessun altro puo' scriverci."""
        try:
            st = self.path.stat()
        except OSError:
            return False
        if not hasattr(os, "getuid"):
            return True  # Windows: %APPDATA% e' gia' privata del tuo utente
        return st.st_uid == os.getuid() and not (st.st_mode & (stat.S_IWGRP | stat.S_IWOTH))

    @staticmethod
    def command_id(cmd):
        return hashlib.sha256(cmd.encode()).hexdigest()

    def pending_commands(self):
        cmds = []
        for r in self.rules:
            for c in r.commands():
                if self.command_id(c) not in self.approved and c not in cmds:
                    cmds.append(c)
        return cmds

    def start(self):
        """Chiamato da Byte quando e' pronto: chiede i comandi da approvare e accende «avvio»."""
        self._started = True
        self._asked_hash = None
        self._check_commands()
        self.fire("avvio")

    def _check_commands(self):
        if not self._started:
            return
        pending = self.pending_commands()
        key = tuple(pending)
        if pending and key != self._asked_hash:
            self._asked_hash = key
            self.approve_commands.emit(pending)

    def approve(self, cmds):
        self.approved |= {self.command_id(c) for c in cmds}
        self.save_state()

    # ---------- eventi ----------
    def fire(self, trigger, **event):
        """Un ingresso si e' acceso: accende tutte le regole che ci corrispondono."""
        event["tipo"] = trigger
        fired = False
        for rule in self.rules:
            if rule.enabled and rule.trigger == trigger and rule.matches(event):
                fired |= self.run(rule, event)
        return fired

    def run_by_name(self, name, event=None, depth=0):
        for rule in self.rules:
            if rule.name.lower() == str(name).lower():
                return self.run(rule, dict(event or {}, tipo="manuale"), depth=depth, check=False)
        self.message.emit(_("Non trovo la regola «{name}».", name=name))
        return False

    def context(self):
        st = self._desktop_state()
        f = st.get("focus")
        app = f["app"] if f else None
        return {"now": datetime.datetime.now(), "app": app, "categoria": self.pet.attention.focused_category(),
                "dnd": st.get("dnd"), "counters": self.counters, "charging": self._charging}

    def run(self, rule, event, depth=0, check=True):
        if depth > MAX_CHAIN:
            self.message.emit(_("Troppe regole a catena (fermo «{name}»).", name=rule.name))
            return False
        if check and not rule.conditions_ok(self.context()):
            return False
        now = time.time()
        self._fires = [t for t in self._fires if now - t < 60]
        if len(self._fires) >= MAX_FIRES_PER_MINUTE:
            # circuito impazzito: si ferma da solo (e lo dice una volta sola)
            if now - self._warned_at > 60:
                self._warned_at = now
                self.message.emit(_("Troppe regole in un minuto: mi fermo un attimo (ultima: «{name}»).",
                                     name=rule.name))
            return False
        self._fires.append(now)
        self.log = (self.log + [(time.strftime("%H:%M"), rule.name)])[-10:]
        self._run_actions(rule, list(rule.actions), event, depth)
        return True

    def _run_actions(self, rule, actions, event, depth):
        while actions:
            a = actions.pop(0)
            if "aspetta" in a:
                QTimer.singleShot(int(_seconds(a["aspetta"]) * 1000),
                                  lambda: self._run_actions(rule, actions, event, depth))
                return
            try:
                self._do(rule, a, event, depth)
            except Exception as e:  # una regola sbagliata non deve far cadere Byte
                self.message.emit(f"«{rule.name}»: {e}")

    def fill(self, text, event):
        now = datetime.datetime.now()
        values = {"ora": now.strftime("%H:%M"), "data": now.strftime("%d/%m/%Y"),
                  "app": event.get("app") or self.context().get("app") or "",
                  "file": event.get("file", ""), "etichetta": event.get("etichetta", ""),
                  "minuti": str(int(event.get("minuti", 0))), "batteria": str(self._battery()[0] or "?"),
                  "testo": event.get("testo", "")}

        def sub(m):
            key = m.group(1)
            key = EN_PLACEHOLDERS.get(key, key)
            if key.startswith("counter:"):
                key = "contatore:" + key.split(":", 1)[1]
            if key.startswith("contatore:"):
                return str(self.counters.get(key.split(":", 1)[1], 0))
            return values.get(key, m.group(0))
        return re.sub(r"\{([^{}\s]+)\}", sub, str(text))

    def _do(self, rule, a, event, depth):
        pet = self.pet
        if "dici" in a:
            text = self.fill(a["dici"], event)
            pet.say(text, float(a.get("secondi", pet._read_time(text))), reply=True)
        if "salta" in a:
            pet.rule_jump(int(a["salta"]) if not isinstance(a["salta"], bool) else 1)
        if a.get("festa"):
            pet.rule_party()
        if a.get("dormi"):
            pet.set_state("sleep", float(a["dormi"]) if not isinstance(a["dormi"], bool) else 30)
        if a.get("sveglia") and pet.state == "sleep":
            pet.set_state("idle", 2)
        if a.get("vai_schermo"):
            pet._start_travel()
        if "accessorio" in a:
            from . import accessories
            aid = str(a["accessorio"])
            slot = a.get("slot")
            if not slot:
                slot = accessories.all_accessories().get(aid, {}).get("slot", "head")
            pet.set_accessory(slot, aid, quiet=True)
        if "skin" in a:
            pet.set_skin(str(a["skin"]), quiet=True)
        if "suono" in a:
            from .pet import play_alarm_sound, play_sound
            if a["suono"] is True:
                play_alarm_sound()
            elif a["suono"]:
                play_sound(_expand(a["suono"]))
        if "notifica" in a:
            from .pet import desktop_notification
            desktop_notification(str(a.get("titolo", "Byte")), self.fill(a["notifica"], event))
        if "timer" in a:
            pet.assistant.add_timer(_seconds(a["timer"]), self.fill(a.get("etichetta", ""), event))
        if "apri" in a:
            self._open(self.fill(a["apri"], event))
        if "comando" in a:
            self._command(rule, a, event)
        if "contatore" in a:
            self._counter(str(a["contatore"]), a, depth)
        if "esegui_regola" in a:
            self.run_by_name(a["esegui_regola"], event, depth + 1)

    def _open(self, target):
        open_target(target)

    def _command(self, rule, a, event):
        cmd = str(a["comando"])
        if self.command_id(cmd) not in self.approved:
            self.message.emit(_("«{name}»: il comando non è ancora approvato.", name=rule.name))
            return
        if not self.file_is_safe():
            self.message.emit(_("Non eseguo comandi: il file delle regole può essere modificato da altri utenti."))
            return
        # i dati dell'evento passano come variabili d'ambiente, mai dentro il comando
        env = dict(os.environ, BYTE_EVENTO=event.get("tipo", ""), BYTE_APP=str(event.get("app") or ""),
                   BYTE_FILE=str(event.get("file") or ""), BYTE_ETICHETTA=str(event.get("etichetta") or ""),
                   BYTE_TESTO=str(event.get("testo") or ""))
        say = a.get("dici_risultato")
        try:
            proc = subprocess.Popen(**shell_command(cmd), env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE if say else subprocess.DEVNULL,
                                    stderr=subprocess.STDOUT if say else subprocess.DEVNULL, text=True)
        except OSError as e:
            self.message.emit(_("«{name}»: non riesco a eseguire il comando ({e})", name=rule.name, e=e))
            return
        if say:
            self._watch_output(rule, proc, time.time())

    def _watch_output(self, rule, proc, started):
        if proc.poll() is None:
            if time.time() - started > COMMAND_TIMEOUT:
                proc.kill()
                self.message.emit(_("«{name}»: il comando ci mette troppo, l'ho fermato.", name=rule.name))
                return
            QTimer.singleShot(200, lambda: self._watch_output(rule, proc, started))
            return
        out = (proc.stdout.read() or "").strip()
        lines = out.splitlines()
        text = "\n".join(lines[:6])[:400] or _("(nessun risultato)")
        if len(lines) > 6:
            text += "\n…"
        self.pet.say(text, self.pet._read_time(text) + 2, reply=True)

    def _counter(self, name, a, depth):
        old = self.counters.get(name, 0)
        if "imposta" in a:
            new = int(a["imposta"])
        else:
            new = old + int(a.get("aggiungi", 1))
        self.counters[name] = new
        self.save_state()
        if new != old:
            self.fire_counter(name, new, depth)

    def fire_counter(self, name, value, depth=0):
        for rule in self.rules:
            if rule.enabled and rule.trigger == "contatore" and rule.matches(
                    {"contatore": name, "valore": value}):
                self.run(rule, {"tipo": "contatore", "contatore": name, "valore": value}, depth + 1)

    # ---------- cosa succede: controlli ogni secondo ----------
    def _desktop_state(self):
        w = getattr(self.pet, "watcher", None)
        return w.state if w else {}

    def _tick(self):
        self._ticks += 1
        try:
            st = self.path.stat()
            if st.st_mtime != self._mtime:
                self.reload()
        except FileNotFoundError:
            if self._mtime is not None:
                self.rules, self._mtime = [], None
        if not self.rules:
            return
        self._check_clock()
        self._check_desktop()
        if self._ticks % 5 == 0:
            self._check_folders()
        if self._ticks % 30 == 1:
            self._check_battery()

    def _check_clock(self):
        now = datetime.datetime.now()
        minute = now.hour * 60 + now.minute
        if minute != self._last_minute:
            first = self._last_minute is None
            self._last_minute = minute
            if not first:
                self.fire("ora", minuto=minute)
        t = time.time()
        for rule in self.rules:
            if rule.trigger == "ogni" and t - self._every_last.get(rule.name, t) >= rule.every:
                self._every_last[rule.name] = t
                self.fire("ogni", regola=rule.name)

    def _check_desktop(self):
        st = self._desktop_state()
        f = st.get("focus")
        app = f["app"] if f else None
        from .attention import category
        prev = self._prev
        if "app" in prev and app != prev["app"]:
            if prev["app"]:
                self.fire("lasci_app", app=prev["app"], categoria=category(prev["app"], self.pet.cfg))
            if app:
                self.fire("app", app=app, categoria=category(app, self.pet.cfg))
        playing = list(st.get("media_playing", []))
        if "playing" in prev:
            for p in playing:
                if p not in prev["playing"]:
                    self.fire("riproduzione_inizia", app=p.split()[0] if p else "")
            for p in prev["playing"]:
                if p not in playing:
                    self.fire("riproduzione_finisce", app=p.split()[0] if p else "")
        dnd = bool(st.get("dnd"))
        if "dnd" in prev and dnd != prev["dnd"]:
            self.fire("non_disturbare_attivo" if dnd else "non_disturbare_spento")
        self._prev = {"app": app, "playing": playing, "dnd": dnd}

    def _check_folders(self):
        for rule in self.rules:
            if rule.trigger != "file_nuovo" or not rule.enabled:
                continue
            folder = _expand(rule.raw["cartella"])
            try:
                names = {p.name for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")}
            except OSError:
                continue
            seen = self._folders.get(folder)
            self._folders[folder] = names
            if seen is None:
                continue  # prima occhiata: i file che c'erano gia' non contano
            for name in sorted(names - seen):
                if name.endswith((".part", ".crdownload", ".tmp")):
                    continue  # download non ancora finito
                self.fire("file_nuovo", cartella=folder, file=name)

    @staticmethod
    def _battery():
        return battery()

    def _check_battery(self):
        level, charging = self._battery()
        if level is None:
            return
        if self._charging is not None and charging != self._charging:
            self.fire("carica_collegata" if charging else "carica_scollegata")
        self._charging = charging
        if charging:
            self._battery_low_sent.clear()
            return
        for rule in self.rules:
            if rule.trigger == "batteria_bassa":
                limit = int(rule.raw.get("sotto", 20))
                if level < limit and limit not in self._battery_low_sent:
                    self._battery_low_sent.add(limit)
                    self.fire("batteria_bassa", soglia=limit)

    # ---------- per il menu e «Cosa vedi?» ----------
    def manual_rules(self):
        return [r.name for r in self.rules if r.trigger == "manuale" and r.enabled]

    def summary(self):
        if self.error:
            return (_("Regole: errore nel file → {e}", e=self.error) + "\n"
                    + _("(intanto uso le {n} regole di prima)", n=len(self.rules)))
        if not self.rules:
            return _("Regole: nessuna (Click destro → Regole → Apri il file delle regole)")
        line = _("Regole: {n} attive", n=sum(r.enabled for r in self.rules))
        if self.log:
            line += "\n" + _("Ultime scattate: {list}", list=", ".join(f"{t} {n}" for t, n in self.log[-5:]))
        if self.counters:
            line += "\n" + _("Contatori: {list}",
                              list=", ".join(f"{k} = {v}" for k, v in sorted(self.counters.items())))
        return line

