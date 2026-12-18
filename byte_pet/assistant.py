"""Byte assistente: timer, promemoria, lista delle cose da fare, note, calcoli.

Capisce frasi in italiano senza internet. Se l'IA locale (Ollama) e' attiva,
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

HELP = (
    "Posso fare:\n"
    "• timer 10 minuti pasta\n"
    "• ricordami alle 17 di chiamare Marco\n"
    "• aggiungi latte / cosa devo fare? / fatto latte\n"
    "• nota idea per il progetto / leggi note\n"
    "• quanto fa 23*4 / che ore sono\n"
    "• quanto manca? / annulla timer"
)

UNITS = {
    "s": 1, "sec": 1, "secondo": 1, "secondi": 1,
    "m": 60, "min": 60, "minuto": 60, "minuti": 60,
    "h": 3600, "ora": 3600, "ore": 3600,
}
NUM_WORDS = {"un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7,
             "otto": 8, "nove": 9, "dieci": 10, "quindici": 15, "venti": 20, "trenta": 30, "quaranta": 40,
             "quarantacinque": 45, "cinquanta": 50, "sessanta": 60, "novanta": 90}
FILLER = {"per", "di", "il", "lo", "la", "i", "gli", "le", "un", "una", "uno", "che", "a", "da", "mi", "e"}

_DURATION = re.compile(
    r"\b(\d+(?:[.,]\d+)?|" + "|".join(NUM_WORDS) + r")\s*(" + "|".join(sorted(UNITS, key=len, reverse=True)) + r")\b")


def _num(token):
    return NUM_WORDS.get(token) or float(token.replace(",", "."))


def parse_duration(text):
    """Restituisce (secondi, testo senza la durata) oppure (None, testo)."""
    total, rest = 0.0, text
    for m in list(_DURATION.finditer(text)):
        total += _num(m.group(1)) * UNITS[m.group(2)]
        rest = rest.replace(m.group(0), " ")
    for phrase, secs in (("mezz'ora", 1800), ("mezzora", 1800), ("un quarto d'ora", 900), ("un'ora", 3600)):
        if phrase in rest:
            total += secs
            rest = rest.replace(phrase, " ")
    if re.search(r"\be mezza\b", rest) and total:
        total += 1800
        rest = re.sub(r"\be mezza\b", " ", rest)
    rest = re.sub(r"\b(tra|fra)\b", " ", rest) if total else rest
    return (int(total) if total else None), rest


def parse_clock(text, now=None):
    """'alle 17', 'alle 17:30', 'domani alle 9.15' -> (timestamp, testo rimanente)."""
    now = now or dt.datetime.now()
    m = re.search(r"\b(domani\s+)?(?:alle|all'|per le|verso le)\s*(\d{1,2})(?:[:.](\d{2}))?\b", text)
    if not m:
        return None, text
    hour, minute = int(m.group(2)), int(m.group(3) or 0)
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
    day = "" if when.date() == today else ("domani " if when.date() == today + dt.timedelta(days=1)
                                           else when.strftime("il %d/%m "))
    return f"{day}alle {when.strftime('%H:%M')}"


def fmt_duration(secs):
    secs = int(round(secs))
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    parts = []
    if h:
        parts.append(f"{h} or{'a' if h == 1 else 'e'}")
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
    for word, sym in (("più", "+"), ("piu", "+"), ("meno", "-"), ("per", "*"), ("diviso", "/"), ("x", "*"),
                      ("×", "*"), ("÷", "/"), ("alla", "**"), ("^", "**")):
        e = re.sub(rf"(?<=[\d\s)]){re.escape(word)}(?=[\s\d(])", sym, e) if word.isalpha() else e.replace(word, sym)
    if not re.fullmatch(r"[\d\s.+\-*/%()]+", e) or not re.search(r"\d", e):
        raise ValueError("non è un calcolo")
    value = _eval(ast.parse(e, mode="eval"))
    if isinstance(value, float):
        value = round(value, 6)
        if value.is_integer():
            value = int(value)
    return f"{value}".replace(".", ",")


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
                text = f"Promemoria: {t['label']}" if t["label"] else "Promemoria!"
            else:
                text = f"Tempo scaduto: {t['label']}!" if t["label"] else "Tempo scaduto!"
            if late > 120:  # e' scaduto mentre Byte era chiuso
                text += f" (era per le {time.strftime('%H:%M', time.localtime(t['due']))})"
            self.alarm.emit(text)
            self.expired.emit(t["label"] or "", t["kind"])

    def pending(self):
        return sorted(self.data["timers"], key=lambda t: t["due"])

    # ---------- comandi ----------
    def handle(self, text):
        """Restituisce la risposta, oppure None se ci pensa l'IA locale (arrivera' con `reply`)."""
        raw = text.strip()
        t = raw.lower().strip(" ?!.")
        t = re.sub(r"\s+", " ", t)
        if not t:
            return "Dimmi pure!"

        if t in ("aiuto", "help", "cosa sai fare", "che sai fare", "comandi"):
            return HELP
        if t in ("ciao", "ehi", "hey", "buongiorno", "buonasera"):
            return "Ciao! Scrivi «aiuto» per vedere cosa so fare."
        if re.search(r"\bche ore? (sono|è)\b|^ora$|\bche ora\b", t):
            return f"Sono le {time.strftime('%H:%M')}."
        if re.search(r"\bche giorno\b|\boggi che\b|\bche data\b", t):
            giorni = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
            mesi = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
                    "settembre", "ottobre", "novembre", "dicembre"]
            d = dt.date.today()
            return f"Oggi è {giorni[d.weekday()]} {d.day} {mesi[d.month - 1]}."

        # annullare
        m = re.match(r"^(annulla|cancella|ferma|stop|togli|elimina)\s+(tutti i |il |i |l')?(timer|promemoria|sveglia)\s*(.*)$", t)
        if m:
            return self._cancel(m.group(4), everything=bool(m.group(2) and "tutti" in m.group(2)))

        # elenco timer
        if re.search(r"\bquanto manca\b|^(i miei |che )?(timer|promemoria)( ho| attivi)?$|^timer\?$", t):
            return self._list_timers()

        # timer
        if re.match(r"^(timer|sveglia|conto alla rovescia|metti (un )?timer|imposta (un )?timer|avvisami)\b", t) \
                or re.match(r"^(tra|fra) ", t):
            secs, rest = parse_duration(t)
            if secs is None:
                return "Quanto lungo? Es: «timer 10 minuti pasta»."
            if secs > 7 * 86400:
                return "È un po' tanto per un timer! Massimo una settimana."
            rest = re.sub(r"^(metti|imposta)?\s*(un\s+)?(timer|sveglia|conto alla rovescia|avvisami)\b", " ", rest)
            label = original_case(raw, clean_label(rest))
            self.add_timer(secs, label)
            return f"Timer di {fmt_duration(secs)}" + (f" per «{label}»" if label else "") + " partito!"

        # promemoria
        if re.match(r"^(ricordami|ricorda(mi)?|promemoria|non farmi dimenticare)\b", t):
            body = re.sub(r"^(ricordami|ricordami|ricorda(mi)?|promemoria|non farmi dimenticare)\s*(che\s+|di\s+)?", "", t)
            when, rest = parse_clock(body)
            if when is None:
                secs, rest = parse_duration(body)
                if secs is not None:
                    when = time.time() + secs
            if when is None:
                return "Quando? Es: «ricordami alle 17 di chiamare Marco» o «ricordami tra 20 minuti di uscire»."
            label = original_case(raw, clean_label(re.sub(r"^\s*(di|che)\s+", " ", rest))) or "quella cosa"
            self.add_reminder(when, label)
            return f"Ok! {fmt_when(when).capitalize()} ti ricordo: {label}."

        # lista delle cose da fare
        m = re.match(r"^(aggiungi|da fare|lista|metti in lista|devo)\s*:?\s+(.+)$", t)
        if m and not re.match(r"^(cosa|che)\b", m.group(2)):
            item = raw[len(raw) - len(m.group(2)):].strip() if raw.lower().endswith(m.group(2)) else m.group(2)
            item = re.sub(r"\s+(alla|in) lista$", "", item, flags=re.I)
            self.data["todos"].append({"text": item, "done": False})
            self.save()
            return f"Aggiunto: {item}"
        if re.search(r"\bcosa (devo|c'è da) fare\b|^(la )?(mia )?lista$|^da fare$|^mostra (la )?lista$|^cose da fare$", t):
            return self._list_todos()
        m = re.match(r"^(fatto|ho fatto|completato|finito|rimuovi|cancella dalla lista|spunta)\s+(.+)$", t)
        if m:
            return self._done(m.group(2))
        if t in ("svuota lista", "svuota la lista", "cancella lista", "cancella la lista"):
            n = len(self.data["todos"])
            self.data["todos"] = []
            self.save()
            return f"Lista svuotata ({n} cose)."

        # note
        m = re.match(r"^(nota|annota|appunta|scrivi)\s*:?\s+(.+)$", t)
        if m and m.group(2) not in ("note", "le note"):
            note = raw.split(None, 1)[1].lstrip(": ").strip() if len(raw.split(None, 1)) > 1 else m.group(2)
            self.data["notes"].append({"text": note, "time": time.strftime("%d/%m %H:%M")})
            self.save()
            return "Annotato!"
        if re.match(r"^(leggi |mostra |le mie |le )?note$", t):
            notes = self.data["notes"][-6:]
            if not notes:
                return "Non hai note. Scrivi «nota ...» per aggiungerne una."
            return "Le tue note:\n" + "\n".join(f"• {n['text']}" for n in notes)
        if t in ("cancella note", "cancella le note", "svuota note"):
            self.data["notes"] = []
            self.save()
            return "Note cancellate."

        # calcoli
        expr = re.sub(r"^(quanto fa|quanto è|calcola|conta)\s+", "", t)
        try:
            return f"{expr.strip()} = {calculate(expr)}"
        except (ValueError, SyntaxError, ZeroDivisionError, OverflowError) as e:
            if isinstance(e, ZeroDivisionError):
                return "Non si divide per zero, nemmeno al Polo Sud!"

        # niente: proviamo con l'IA locale
        if self.cfg is not None and self.cfg["llm"].get("enabled"):
            self._ask_llm(raw)
            return None
        return "Non ho capito... Scrivi «aiuto» per vedere cosa so fare."

    def _cancel(self, what, everything=False):
        timers = self.data["timers"]
        if not timers:
            return "Non ci sono timer attivi."
        if everything or what in ("tutto", "tutti"):
            n = len(timers)
            self.data["timers"] = []
            self.save()
            return f"Annullati {n} timer e promemoria."
        what = clean_label(what)
        match = [x for x in timers if what and what in x["label"].lower()] if what else []
        target = match[0] if match else max(timers, key=lambda x: x["due"] if not what else 0)
        if what and not match:
            return f"Non trovo un timer «{what}»."
        timers.remove(target)
        self.save()
        return "Annullato" + (f": {target['label']}" if target["label"] else "") + "."

    def _list_timers(self):
        items = self.pending()
        if not items:
            return "Nessun timer attivo."
        now = time.time()
        lines = []
        for x in items[:6]:
            left = fmt_duration(max(0, x["due"] - now))
            label = x["label"] or ("promemoria" if x["kind"] == "reminder" else "timer")
            lines.append(f"• {label}: tra {left} ({fmt_when(x['due'])})")
        return "\n".join(lines)

    def _list_todos(self):
        todos = [x for x in self.data["todos"] if not x["done"]]
        if not todos:
            return "Lista vuota! Scrivi «aggiungi ...»."
        extra = f"\n…e altre {len(todos) - 6}" if len(todos) > 6 else ""
        return "Da fare:\n" + "\n".join(f"• {x['text']}" for x in todos[:6]) + extra

    def _done(self, what):
        what = clean_label(what)
        for x in self.data["todos"]:
            if not x["done"] and what and (what in x["text"].lower() or x["text"].lower() in what):
                self.data["todos"].remove(x)
                self.save()
                left = len([y for y in self.data["todos"] if not y["done"]])
                return f"Bravo! Tolto «{x['text']}»." + (f" Ne restano {left}." if left else " Lista finita!")
        return f"Non trovo «{what}» nella lista."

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
            '{"intent":"chat","reply":"risposta brevissima in italiano, massimo 15 parole"}\n'
            f"Ora sono le {time.strftime('%H:%M')}. Richiesta: {text}"
        )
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
                self.reply.emit("Non ho capito... Scrivi «aiuto» per vedere cosa so fare.")
        threading.Thread(target=run, daemon=True).start()

    def _run_intent(self, a):
        intent = a.get("intent")
        if intent == "timer" and a.get("seconds"):
            secs = int(a["seconds"])
            self.add_timer(secs, str(a.get("label", "")))
            return f"Timer di {fmt_duration(secs)} partito!"
        if intent == "reminder":
            label = str(a.get("label", "")) or "quella cosa"
            if a.get("at"):
                when, _ = parse_clock("alle " + str(a["at"]))
            else:
                when = time.time() + int(a.get("in_seconds", 0)) if a.get("in_seconds") else None
            if when:
                self.add_reminder(when, label)
                return f"Ok! {fmt_when(when).capitalize()} ti ricordo: {label}."
        if intent == "todo_add" and a.get("text"):
            self.data["todos"].append({"text": str(a["text"]), "done": False})
            self.save()
            return f"Aggiunto: {a['text']}"
        if intent == "todo_list":
            return self._list_todos()
        if intent == "note_add" and a.get("text"):
            self.data["notes"].append({"text": str(a["text"]), "time": time.strftime("%d/%m %H:%M")})
            self.save()
            return "Annotato!"
        if intent == "chat" and a.get("reply"):
            return str(a["reply"])[:120]
        return "Non ho capito... Scrivi «aiuto» per vedere cosa so fare."
