"""Frasi generate da un modello locale (Ollama). Facoltativo e spento di default.

Byte parla solo con un server sul tuo computer (localhost): niente cloud.
"""

import json
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from PySide6.QtCore import QObject, Signal

from .i18n import _, is_english

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

PROMPT = (
    "Sei Byte, un piccolo pinguino in pixel art che vive sul desktop di qualcuno. "
    "Scrivi UNA sola frase brevissima (massimo 8 parole), in {lang}, tenera e spiritosa, "
    "senza virgolette, senza emoji, senza spiegazioni.\n"
    "Contesto: sono le {time}; il tuo umore: {mood}; stai {action}; "
    "l'umano sta usando: {app}."
)


class LocalLLM(QObject):
    line_ready = Signal(str)
    status = Signal(str)

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self._busy = False

    @property
    def enabled(self):
        return bool(self.cfg["llm"].get("enabled"))

    def _url(self, path):
        base = self.cfg["llm"].get("url", "http://localhost:11434").rstrip("/")
        if urlparse(base).hostname not in LOCAL_HOSTS:
            raise ValueError(_("per privacy Byte parla solo con un server locale (localhost)"))
        return base + path

    def check(self):
        """Controlla in background che Ollama risponda; emette status."""
        def run():
            try:
                with urllib.request.urlopen(self._url("/api/tags"), timeout=3) as r:
                    models = [m["name"] for m in json.load(r).get("models", [])]
                want = self.cfg["llm"]["model"]
                if not any(m == want or m.startswith(want + ":") or want.startswith(m) for m in models):
                    self.status.emit(_("Non trovo il modello {m}. Prova: ollama pull {m}", m=want))
                else:
                    self.status.emit("ok")
            except (urllib.error.URLError, OSError, ValueError) as e:
                self.status.emit(_("Ollama non risponde ({e})", e=e))
        threading.Thread(target=run, daemon=True).start()

    def ask(self, mood, action, app):
        if not self.enabled or self._busy:
            return
        self._busy = True
        prompt = PROMPT.format(time=time.strftime("%H:%M"), mood=mood, action=action, app=app or "niente di speciale",
                               lang="inglese" if is_english() else "italiano")

        def run():
            try:
                body = json.dumps({"model": self.cfg["llm"]["model"], "prompt": prompt, "stream": False,
                                   "options": {"num_predict": 30, "temperature": 0.9}}).encode()
                req = urllib.request.Request(self._url("/api/generate"), data=body,
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    text = json.load(r).get("response", "")
                line = text.strip().splitlines()[0].strip(' "\'«»*') if text.strip() else ""
                if line:
                    self.line_ready.emit(line[:60])
            except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError):
                pass
            finally:
                self._busy = False
        threading.Thread(target=run, daemon=True).start()
