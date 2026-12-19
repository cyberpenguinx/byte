"""Byte assistente: timer, promemoria, lista delle cose da fare, note, calcoli.

Capisce frasi in italiano e in inglese senza internet. Se l'IA locale (Ollama) e' attiva,
capisce anche frasi piu' libere. Tutto resta in ~/.local/share/byte/assistant.json.
"""

import ast
import datetime as dt
import json
import operator
import re
import threading
import time
import urllib.request

from PySide6.QtCore import QObject, QTimer, Signal

from .config import data_dir
from .i18n import _, is_english

HELP = (
    "Posso fare:\n"
    "• timer 10 minuti pasta\n"
    "• ricordami alle 17 di chiamare Marco\n"
    "• aggiungi latte / cosa devo fare? / fatto latte\n"
    "• nota idea per il progetto / leggi note\n"
    "• quanto fa 23*4 / che ore sono\n"
    "• quanto manca? / annulla timer"
)
# per i comandi in inglese: vedi lang_en.EN[HELP]

UNITS = {
    "s": 1, "sec": 1, "secondo": 1, "secondi": 1, "second": 1, "seconds": 1, "secs": 1,
    "m": 60, "min": 60, "minuto": 60, "minuti": 60, "minute": 60, "minutes": 60, "mins": 60,
    "h": 3600, "ora": 3600, "ore": 3600, "hour": 3600, "hours": 3600, "hr": 3600, "hrs": 3600,
}
NUM_WORDS = {"un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7,
             "otto": 8, "nove": 9, "dieci": 10, "quindici": 15, "venti": 20, "trenta": 30, "quaranta": 40,
             "quarantacinque": 45, "cinquanta": 50, "sessanta": 60, "novanta": 90,
             "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
             "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
             "fifty": 50, "sixty": 60, "ninety": 90}
FILLER = {"per", "di", "il", "lo", "la", "i", "gli", "le", "un", "una", "uno", "che", "a", "da", "mi", "e",
          "to", "the", "an", "for", "of", "that", "me", "my", "and", "about", "on", "in"}

# un numero in cifre puo' stare attaccato all'unita' ("10m"), uno in lettere no ("a m" non e' "am")
_DURATION = re.compile(
    r"\b(?:(\d+(?:[.,]\d+)?)\s*|(" + "|".join(NUM_WORDS) + r")\s+)("
    + "|".join(sorted(UNITS, key=len, reverse=True)) + r")\b")


def _num(token):
    return NUM_WORDS.get(token) or float(token.replace(",", "."))


def parse_duration(text):
    """Restituisce (secondi, testo senza la durata) oppure (None, testo)."""
    total, rest = 0.0, text
    # prima le frasi fisse: in "half an hour" c'e' anche "an hour"
    for phrase, secs in (("mezz'ora", 1800), ("mezzora", 1800), ("un quarto d'ora", 900), ("un'ora", 3600),
                         ("half an hour", 1800), ("half hour", 1800), ("a quarter of an hour", 900),
                         ("quarter of an hour", 900), ("quarter hour", 900)):
        if phrase in rest:
            total += secs
            rest = rest.replace(phrase, " ")
    for m in list(_DURATION.finditer(rest)):
        total += _num(m.group(1) or m.group(2)) * UNITS[m.group(3)]
        rest = rest.replace(m.group(0), " ", 1)
    if re.search(r"\be mezza\b", rest) and total:
        total += 1800
        rest = re.sub(r"\be mezza\b", " ", rest)
    if re.search(r"\band a half\b", rest) and total:
        total += 1800
        rest = re.sub(r"\band a half\b", " ", rest)
    rest = re.sub(r"\b(tra|fra|in)\b", " ", rest) if total else rest
    return (int(total) if total else None), rest


def parse_clock(text, now=None):
    """'alle 17', 'alle 17:30', 'domani alle 9.15', 'at 5pm', 'tomorrow at 9:15' -> (timestamp, resto)."""
    now = now or dt.datetime.now()
    m = re.search(r"\b((?:domani|tomorrow)\s+)?(?:alle|all'|per le|verso le|at|by)\s*(\d{1,2})(?:[:.](\d{2}))?"
                  r"(?:\s*(am|pm|a\.m\.|p\.m\.))?(?=\s|$|[,.!?])", text)
    if not m:
        return None, text
    hour, minute = int(m.group(2)), int(m.group(3) or 0)
    ampm = (m.group(4) or "").replace(".", "")
    if ampm and not 1 <= hour <= 12:
        return None, text
    if ampm == "pm" and hour < 12:
        hour += 12
    elif ampm == "am" and hour == 12:
        hour = 0
    if hour > 23 or minute > 59:
        return None, text
    when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if m.group(1):
        when += dt.timedelta(days=1)
    elif when <= now:
        when += dt.timedelta(days=1)
    return when.timestamp(), text.replace(m.group(0), " ")


def clean_label(text):
    words = [w for w in re.split(r"\s+", text.strip(" .,!?:")) if w]
    while words and words[0] in FILLER:
        words.pop(0)
    while words and words[-1] in FILLER:
        words.pop()
    return " ".join(words)


def original_case(raw, label):
    """Ritrova `label` (minuscolo) dentro il testo originale, con le sue maiuscole."""
    i = raw.lower().find(label)
    return raw[i:i + len(label)] if label and i >= 0 else label


def fmt_when(ts):
    when = dt.datetime.fromtimestamp(ts)
    today = dt.date.today()
    hm = when.strftime("%H:%M")
    if when.date() == today:
        return _("alle {hm}", hm=hm)
    if when.date() == today + dt.timedelta(days=1):
        return _("domani alle {hm}", hm=hm)
    return _("il {day} alle {hm}", day=when.strftime("%d/%m"), hm=hm)


def fmt_duration(secs):
    secs = int(round(secs))
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    parts = []
    if h:
        parts.append(_("{n} ora", n=h) if h == 1 else _("{n} ore", n=h))
    if m:
        parts.append(f"{m} min")
    if s and not h:
        parts.append(f"{s} s")
    return " ".join(parts) or "0 s"


# ---------- calcolatrice sicura ----------
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        if isinstance(node.op, ast.Pow) and abs(_eval(node.right)) > 100:
            raise ValueError("troppo grande")
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    raise ValueError("espressione non valida")


def calculate(expr):
    e = expr.lower().replace(",", ".")
    e = re.sub(r"\bdivided by\b", "diviso", e)
    e = re.sub(r"\b(to the power of|to the)\b", "alla", e)
    e = re.sub(r"\bmultiplied by\b", "per", e)
    for word, sym in (("più", "+"), ("piu", "+"), ("plus", "+"), ("meno", "-"), ("minus", "-"), ("per", "*"),
                      ("times", "*"), ("diviso", "/"), ("over", "/"), ("x", "*"),
                      ("×", "*"), ("÷", "/"), ("alla", "**"), ("^", "**")):
        e = re.sub(rf"(?<=[\d\s)]){re.escape(word)}(?=[\s\d(])", sym, e) if word.isalpha() else e.replace(word, sym)
    if not re.fullmatch(r"[\d\s.+\-*/%()]+", e) or not re.search(r"\d", e):
        raise ValueError("non è un calcolo")
    value = _eval(ast.parse(e, mode="eval"))
    if isinstance(value, float):
        value = round(value, 6)
        if value.is_integer():
            value = int(value)
    return f"{value}" if is_english() else f"{value}".replace(".", ",")


class Assistant(QObject):
    reply = Signal(str)        # risposta in ritardo (IA locale)
    alarm = Signal(str)        # un timer o un promemoria e' scaduto
    expired = Signal(str, str)  # (etichetta, tipo) per le regole: tipo e' "timer" o "reminder"

    def __init__(self, cfg=None, path=None):
        super().__init__()
        self.cfg = cfg
        self.path = path or data_dir() / "assistant.json"
        self.data = self._load()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_due)
        self.timer.start(1000)

    # ---------- memoria ----------
    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            data = {}
        data.setdefault("timers", [])
        data.setdefault("todos", [])
        data.setdefault("notes", [])
        return data

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    # ---------- timer ----------
    def add_timer(self, seconds, label, kind="timer"):
        self.data["timers"].append({"due": time.time() + seconds, "label": label, "kind": kind,
                                    "length": seconds})
        self.save()

    def add_reminder(self, when, label):
        self.data["timers"].append({"due": when, "label": label, "kind": "reminder"})
        self.save()

    def check_due(self):
        now = time.time()
        due = [t for t in self.data["timers"] if t["due"] <= now]
        if not due:
            return
        self.data["timers"] = [t for t in self.data["timers"] if t["due"] > now]
        self.save()
        for t in due:
            late = now - t["due"]
            if t["kind"] == "reminder":
                text = _("Promemoria: {label}", label=t["label"]) if t["label"] else _("Promemoria!")
            else:
                text = _("Tempo scaduto: {label}!", label=t["label"]) if t["label"] else _("Tempo scaduto!")
            if late > 120:  # e' scaduto mentre Byte era chiuso
                text += " " + _("(era per le {hm})", hm=time.strftime('%H:%M', time.localtime(t['due'])))
            self.alarm.emit(text)
            self.expired.emit(t["label"] or "", t["kind"])

    def pending(self):
        return sorted(self.data["timers"], key=lambda t: t["due"])

    # ---------- comandi ----------
    def handle(self, text):
        """Restituisce la risposta, oppure None se ci pensa l'IA locale (arrivera' con `reply`).

        I comandi si capiscono in italiano e in inglese; la risposta e' nella lingua scelta.
        """
        raw = text.strip()
        t = raw.lower().strip(" ?!.")
        t = re.sub(r"\s+", " ", t).replace("’", "'")
        if not t:
            return _("Dimmi pure!")

        if t in ("aiuto", "help", "cosa sai fare", "che sai fare", "comandi", "what can you do", "commands"):
            return _(HELP)
        if t in ("ciao", "ehi", "hey", "buongiorno", "buonasera", "hi", "hello", "good morning",
                 "good evening", "good afternoon"):
            return _("Ciao! Scrivi «aiuto» per vedere cosa so fare.")
        if re.search(r"\bche ore? (sono|è)\b|^ora$|\bche ora\b|\bwhat time\b|^time$|\bwhat's the time\b", t):
            return _("Sono le {hm}.", hm=time.strftime('%H:%M'))
        if re.search(r"\bche giorno\b|\boggi che\b|\bche data\b|\bwhat day\b|\bwhat's the date\b|"
                     r"\bwhat date\b|\btoday's date\b", t):
            return self._today()

        # annullare
        m = re.match(r"^(annulla|cancella|ferma|stop|togli|elimina|cancel|delete|remove|clear)\s+"
                     r"(tutti i |il |i |l'|all |all the |the |my )?(timers?|promemoria|sveglia|reminders?|alarms?)"
                     r"\s*(.*)$", t)
        if m:
            everything = bool(m.group(2) and re.search(r"tutti|all", m.group(2)))
            return self._cancel(m.group(4), everything=everything)

        # elenco timer
        if re.search(r"\bquanto manca\b|^(i miei |che )?(timer|promemoria)( ho| attivi)?$|^timer\?$|"
                     r"\bhow (long|much time) (is )?left\b|\btime left\b|^(my |active )?(timers|reminders)$", t):
            return self._list_timers()

        # timer
        if re.match(r"^(timer|sveglia|conto alla rovescia|metti (un )?timer|imposta (un )?timer|avvisami|"
                    r"set (a |an )?(timer|alarm)|start (a )?timer|alarm|countdown)\b", t) \
                or re.match(r"^(tra|fra|in) ", t):
            secs, rest = parse_duration(t)
            if secs is None:
                return _("Quanto lungo? Es: «timer 10 minuti pasta».")
            if secs > 7 * 86400:
                return _("È un po' tanto per un timer! Massimo una settimana.")
            rest = re.sub(r"^(metti|imposta|set|start)?\s*(un\s+|a\s+|an\s+)?"
                          r"(timer|sveglia|conto alla rovescia|avvisami|alarm|countdown)\b", " ", rest.strip())
            label = original_case(raw, clean_label(rest))
            if label:
                return self._started_timer(secs, label)
            return self._started_timer(secs, "")

        # promemoria
        reminder = r"^(ricordami|ricorda(mi)?|promemoria|non farmi dimenticare|remind me|reminder|" \
                   r"don't let me forget)\b"
        if re.match(reminder, t):
            body = re.sub(reminder + r"\s*(che\s+|di\s+|to\s+|that\s+|about\s+)?", "", t)
            when, rest = parse_clock(body)
            if when is None:
                secs, rest = parse_duration(body)
                if secs is not None:
                    when = time.time() + secs
            if when is None:
                return _("Quando? Es: «ricordami alle 17 di chiamare Marco» o «ricordami tra 20 minuti di uscire».")
            label = original_case(raw, clean_label(re.sub(r"^\s*(di|che|to|that|about)\s+", " ", rest)))
            return self._added_reminder(when, label or _("quella cosa"))

        # lista delle cose da fare
        m = re.match(r"^(aggiungi|da fare|lista|metti in lista|devo|add|todo|to do|to-do|i need to|i have to|"
                     r"put on the list)\s*:?\s+(.+)$", t)
        if m and not re.match(r"^(cosa|che|what)\b", m.group(2)) and m.group(2) not in ("list", "lista"):
            item = raw[len(raw) - len(m.group(2)):].strip() if raw.lower().endswith(m.group(2)) else m.group(2)
            item = re.sub(r"\s+((alla|in) lista|to (the|my) (list|to-?do list))$", "", item, flags=re.I)
            self.data["todos"].append({"text": item, "done": False})
            self.save()
            return _("Aggiunto: {item}", item=item)
        if re.search(r"\bcosa (devo|c'è da) fare\b|^(la )?(mia )?lista$|^da fare$|^mostra (la )?lista$|"
                     r"^cose da fare$|\bwhat (do i|should i|have i got to) (have to )?do\b|^(my |the )?(to-?do )?list$|"
                     r"^to-?dos?$|^show (my |the )?(to-?do )?list$", t):
            return self._list_todos()
        m = re.match(r"^(fatto|ho fatto|completato|finito|rimuovi|cancella dalla lista|spunta|done|did|finished|"
                     r"completed|tick off|check off|cross off)\s+(.+)$", t)
        if m:
            return self._done(m.group(2))
        if t in ("svuota lista", "svuota la lista", "cancella lista", "cancella la lista", "clear list",
                 "clear the list", "clear my list", "empty the list"):
            n = len(self.data["todos"])
            self.data["todos"] = []
            self.save()
            return _("Lista svuotata ({n} cose).", n=n)

        # note
        m = re.match(r"^(nota|annota|appunta|scrivi|note|write down|jot down|jot)\s*:?\s+(.+)$", t)
        if m and m.group(2) not in ("note", "le note", "notes"):
            note = raw[len(raw) - len(m.group(2)):].strip() if raw.lower().endswith(m.group(2)) else m.group(2)
            self.data["notes"].append({"text": note, "time": time.strftime("%d/%m %H:%M")})
            self.save()
            return _("Annotato!")
        if re.match(r"^(leggi |mostra |le mie |le )?note$|^(read |show |my |read my |show my )?notes$", t):
            notes = self.data["notes"][-6:]
            if not notes:
                return _("Non hai note. Scrivi «nota ...» per aggiungerne una.")
            return _("Le tue note:") + "\n" + "\n".join(f"• {n['text']}" for n in notes)
        if t in ("cancella note", "cancella le note", "svuota note", "clear notes", "delete notes",
                 "delete my notes", "clear my notes"):
            self.data["notes"] = []
            self.save()
            return _("Note cancellate.")

        # calcoli
        expr = re.sub(r"^(quanto fa|quanto è|calcola|conta|what is|what's|whats|how much is|calculate)\s+", "", t)
        try:
            return f"{expr.strip()} = {calculate(expr)}"
        except (ValueError, SyntaxError, ZeroDivisionError, OverflowError) as e:
            if isinstance(e, ZeroDivisionError):
                return _("Non si divide per zero, nemmeno al Polo Sud!")

        # niente: proviamo con l'IA locale
        if self.cfg is not None and self.cfg["llm"].get("enabled"):
            self._ask_llm(raw)
            return None
        return _("Non ho capito... Scrivi «aiuto» per vedere cosa so fare.")

    @staticmethod
    def _today():
        d = dt.date.today()
        if is_english():
            days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
            months = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                      "October", "November", "December"]
            return f"Today is {days[d.weekday()]}, {months[d.month - 1]} {d.day}."
        giorni = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
        mesi = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
                "settembre", "ottobre", "novembre", "dicembre"]
        return f"Oggi è {giorni[d.weekday()]} {d.day} {mesi[d.month - 1]}."

    def _started_timer(self, secs, label):
        self.add_timer(secs, label)
        if label:
            return _("Timer di {d} per «{label}» partito!", d=fmt_duration(secs), label=label)
        return _("Timer di {d} partito!", d=fmt_duration(secs))

    def _added_reminder(self, when, label):
        self.add_reminder(when, label)
        w = fmt_when(when)
        return _("Ok! {when} ti ricordo: {label}.", when=w[:1].upper() + w[1:], label=label)

    def _cancel(self, what, everything=False):
        timers = self.data["timers"]
        if not timers:
            return _("Non ci sono timer attivi.")
        if everything or what in ("tutto", "tutti", "all", "everything"):
            n = len(timers)
            self.data["timers"] = []
            self.save()
            return _("Annullati {n} timer e promemoria.", n=n)
        what = clean_label(what)
        match = [x for x in timers if what and what in x["label"].lower()] if what else []
        target = match[0] if match else max(timers, key=lambda x: x["due"] if not what else 0)
        if what and not match:
            return _("Non trovo un timer «{what}».", what=what)
        timers.remove(target)
        self.save()
        if target["label"]:
            return _("Annullato: {label}.", label=target["label"])
        return _("Annullato.")

    def _list_timers(self):
        items = self.pending()
        if not items:
            return _("Nessun timer attivo.")
        now = time.time()
        lines = []
        for x in items[:6]:
            left = fmt_duration(max(0, x["due"] - now))
            label = x["label"] or (_("promemoria") if x["kind"] == "reminder" else "timer")
            lines.append("• " + _("{label}: tra {left} ({when})", label=label, left=left, when=fmt_when(x["due"])))
        return "\n".join(lines)

    def _list_todos(self):
        todos = [x for x in self.data["todos"] if not x["done"]]
        if not todos:
            return _("Lista vuota! Scrivi «aggiungi ...».")
        extra = "\n" + _("…e altre {n}", n=len(todos) - 6) if len(todos) > 6 else ""
        return _("Da fare:") + "\n" + "\n".join(f"• {x['text']}" for x in todos[:6]) + extra

    def _done(self, what):
        what = clean_label(what)
        for x in self.data["todos"]:
            if not x["done"] and what and (what in x["text"].lower() or x["text"].lower() in what):
                self.data["todos"].remove(x)
                self.save()
                left = len([y for y in self.data["todos"] if not y["done"]])
                text = _("Bravo! Tolto «{item}».", item=x["text"])
                return text + " " + (_("Ne restano {n}.", n=left) if left else _("Lista finita!"))
        return _("Non trovo «{what}» nella lista.", what=what)

    # ---------- IA locale ----------
    def _ask_llm(self, text):
        prompt = (
            "Sei Byte, un pinguino assistente sul desktop. Converti la richiesta dell'utente in UN oggetto JSON, "
            "scegliendo uno di questi formati:\n"
            '{"intent":"timer","seconds":600,"label":"pasta"}\n'
            '{"intent":"reminder","at":"17:30","label":"chiamare Marco"}\n'
            '{"intent":"reminder","in_seconds":1200,"label":"uscire"}\n'
            '{"intent":"todo_add","text":"comprare il latte"}\n'
            '{"intent":"todo_list"}\n'
            '{"intent":"note_add","text":"..."}\n'
            '{"intent":"chat","reply":"risposta brevissima in LINGUA, massimo 15 parole"}\n'
            f"Ora sono le {time.strftime('%H:%M')}. Richiesta: {text}"
        ).replace("LINGUA", "inglese" if is_english() else "italiano")
        cfg = self.cfg["llm"]

        def run():
            try:
                body = json.dumps({"model": cfg["model"], "prompt": prompt, "stream": False, "format": "json",
                                   "options": {"temperature": 0.2, "num_predict": 80}}).encode()
                req = urllib.request.Request(cfg["url"].rstrip("/") + "/api/generate", data=body,
                                             headers={"Content-Type": "application/json"})
                from .llm import LOCAL_HOSTS
                from urllib.parse import urlparse
                if urlparse(cfg["url"]).hostname not in LOCAL_HOSTS:
                    raise ValueError("solo localhost")
                with urllib.request.urlopen(req, timeout=30) as r:
                    answer = json.loads(json.load(r).get("response", "{}"))
                self.reply.emit(self._run_intent(answer))
            except Exception:  # noqa: BLE001 - qualsiasi problema dell'IA: risposta gentile
                self.reply.emit(_("Non ho capito... Scrivi «aiuto» per vedere cosa so fare."))
        threading.Thread(target=run, daemon=True).start()

    def _run_intent(self, a):
        intent = a.get("intent")
        if intent == "timer" and a.get("seconds"):
            return self._started_timer(int(a["seconds"]), str(a.get("label", "")))
        if intent == "reminder":
            label = str(a.get("label", "")) or _("quella cosa")
            if a.get("at"):
                when, _rest = parse_clock("alle " + str(a["at"]))
            else:
                when = time.time() + int(a.get("in_seconds", 0)) if a.get("in_seconds") else None
            if when:
                return self._added_reminder(when, label)
        if intent == "todo_add" and a.get("text"):
            self.data["todos"].append({"text": str(a["text"]), "done": False})
            self.save()
            return _("Aggiunto: {item}", item=a["text"])
        if intent == "todo_list":
            return self._list_todos()
        if intent == "note_add" and a.get("text"):
            self.data["notes"].append({"text": str(a["text"]), "time": time.strftime("%d/%m %H:%M")})
            self.save()
            return _("Annotato!")
        if intent == "chat" and a.get("reply"):
            return str(a["reply"])[:120]
        return _("Non ho capito... Scrivi «aiuto» per vedere cosa so fare.")
