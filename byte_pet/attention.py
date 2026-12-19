"""Quando Byte deve farsi da parte.

Tre modalita':
  normal  -> fa quello che vuole
  quiet   -> stai lavorando: niente fumetti ne' corse, si sposta lontano dalla finestra attiva
  nap     -> lavoro, video, schermo intero, giochi, "Non disturbare", concentrazione:
             dorme in un angolo lontano da quello che fai, cosi' ti fa compagnia lo stesso
  hidden  -> come sopra, ma se hai spento «Invece di sparire, dormi in un angolo»
             (o se c'e' un solo schermo ed e' occupato da un'app a schermo intero)
"""

import re
import time

from .i18n import _

# Nomi delle app: Linux (WM_CLASS), Windows (nome del programma senza .exe) e macOS (nome dell'app).
CATEGORIES = {
    "code": ["code", "code-oss", "vscodium", "codium", "cursor", "jetbrains", "sublime_text", "sublime text",
             "emacs", "gvim", "neovide", "zed", "kate", "gnome-builder", "android-studio", "android studio",
             "geany", "xcode", "devenv", "notepad++", "pycharm", "idea", "intellij", "webstorm", "clion",
             "rider", "goland", "phpstorm", "rustrover", "nova", "bbedit"],
    "terminal": ["gnome-terminal", "org.gnome.console", "kgx", "kitty", "alacritty", "wezterm", "konsole",
                 "tilix", "ptyxis", "foot", "xterm", "terminal", "iterm2", "windowsterminal", "cmd",
                 "powershell", "pwsh", "warp", "ghostty", "hyper", "mintty", "conhost"],
    "office": ["libreoffice", "soffice", "onlyoffice", "obsidian", "notion", "papers", "evince", "okular",
               "zotero", "thunderbird", "texstudio", "lyx", "xournal", "winword", "excel", "powerpnt",
               "onenote", "outlook", "microsoft word", "microsoft excel", "microsoft powerpoint",
               "microsoft outlook", "microsoft onenote", "pages", "numbers", "keynote", "acrobat", "acrord32",
               "sumatrapdf", "mail", "notes"],
    "design": ["gimp", "inkscape", "krita", "blender", "figma", "darktable", "kdenlive", "freecad",
               "shotcut", "audacity", "ardour", "photoshop", "adobe photoshop", "illustrator",
               "adobe illustrator", "affinity", "pixelmator", "sketch", "resolve", "davinci resolve",
               "adobe premiere", "premiere", "final cut pro", "logic pro", "garageband", "fl64", "ableton"],
    "browser": ["firefox", "chromium", "google-chrome", "google chrome", "chrome", "brave", "vivaldi",
                "microsoft-edge", "microsoft edge", "msedge", "librewolf", "epiphany", "zen", "opera",
                "safari", "arc", "orion"],
    "video": ["mpv", "vlc", "totem", "celluloid", "smplayer", "kodi", "stremio", "showtime", "haruna",
              "spotify", "iina", "quicktime player", "potplayer", "mpc-hc", "mpc-be", "tv", "music",
              "music.ui", "video.ui", "infuse"],
    "game": ["steam_app", "steam", "lutris", "heroic", "minecraft", "retroarch", "itch", "epicgameslauncher",
             "battle.net", "riotclient", "gog galaxy", "galaxyclient"],
    "chat": ["discord", "telegram", "slack", "signal", "element", "whatsapp", "teams", "ms-teams",
             "microsoft teams", "messages", "zoom", "zoom.us", "skype"],
}
WORK = {"code", "terminal", "office", "design"}

LINES = {
    "code": ["Bel codice!", "Hai messo i test?", "Compila?", "Un bug alla volta."],
    "terminal": ["sudo pinguino", "Comandi misteriosi...", "ls -la ghiaccio/"],
    "office": ["Quanto scrivi!", "Bel documento."],
    "design": ["Che bei colori!", "Artista!"],
    "browser": ["Cosa cerchi?", "Quante schede..."],
    "chat": ["Saluta da parte mia!", "Chi ti scrive?"],
}


def media_matches(app, playing):
    """Vero se uno dei player che stanno suonando e' l'app `app` (es. 'firefox-esr' ~ 'firefox')."""
    parts = [p for p in re.split(r"[-._ ]", (app or "").lower()) if len(p) >= 3 and p not in ("esr", "stable", "google", "org", "desktop")]
    return any(p in desc for p in parts for desc in playing)


def category(app, cfg=None):
    app = (app or "").lower()
    if cfg:
        if any(app.startswith(a.lower()) for a in cfg.get("extra_work_apps", [])):
            return "code"
        if any(app.startswith(a.lower()) for a in cfg.get("extra_fun_apps", [])):
            return "video"
    for cat, names in CATEGORIES.items():
        if any(app == n or app.startswith(n) for n in names):
            return cat
    return None


class Attention:
    def __init__(self, cfg, watcher):
        self.cfg = cfg
        self.watcher = watcher
        self.focus_session_until = 0.0
        self.work_since = None
        self.last_work_seen = 0.0
        self.last_break_reminder = time.time()
        self.mode, self.reason = "normal", ""

    def start_focus_session(self, minutes):
        self.focus_session_until = time.time() + minutes * 60
        self.focus_session_length = minutes * 60

    def focus_session_progress(self):
        """Quanto ne resta, da 1.0 (appena iniziata) a 0.0 (finita)."""
        length = getattr(self, "focus_session_length", 0)
        return self.focus_session_left() / length if length else 0.0

    def stop_focus_session(self):
        self.focus_session_until = 0.0

    def focus_session_left(self):
        return max(0.0, self.focus_session_until - time.time())

    def focused_app(self):
        f = self.watcher.state.get("focus")
        return f["app"] if f else None

    def focused_monitor(self):
        f = self.watcher.state.get("focus")
        return f.get("monitor") if f else None

    def focused_category(self):
        return category(self.focused_app(), self.cfg)

    def work_minutes(self):
        return (time.time() - self.work_since) / 60 if self.work_since else 0.0

    def update(self):
        now = time.time()
        st = self.watcher.state
        cfg = self.cfg
        f = st.get("focus")
        cat = category(f["app"], cfg) if f else None
        knows_focus = st.get("source") != "none"

        # tiene il conto di quanto stai lavorando (brevi pause nel browser non contano)
        if cat in WORK:
            self.last_work_seen = now
            self.work_since = self.work_since or now
        elif self.work_since and now - self.last_work_seen > 5 * 60:
            self.work_since = None

        # di solito invece di sparire va a dormire in un angolo, cosi' ti fa compagnia lo stesso
        away = "nap" if cfg.get("nap_instead_of_hiding", True) else "hidden"
        app = (f["app"] if f else None) or _("una app")
        mode, reason = "normal", ""
        if self.focus_session_left() > 0:
            mode, reason = away, _("sessione di concentrazione")
        elif cfg["hide_on_fullscreen"] and f and f.get("fullscreen"):
            mode, reason = away, _("{app} è a schermo intero", app=app)
        elif cat == "game":
            mode, reason = away, _("stai giocando ({app})", app=app)
        elif cfg["hide_on_video"] and self._watching_video(st, knows_focus, cat):
            mode, reason = away, _("c'è un video ({app})", app=app)
        elif st.get("dnd") and cfg["hide_on_dnd"]:
            mode, reason = away, _("Non disturbare è attivo")
        elif cfg["quiet_while_working"] and self.work_minutes() >= cfg["work_minutes_before_quiet"]:
            mode, reason = ("nap" if away == "nap" else "quiet"), _("stai lavorando ({app})", app=app)
        self.mode, self.reason = mode, reason
        return mode

    def _watching_video(self, st, knows_focus, cat):
        if knows_focus and not st.get("media_known", True):
            # Windows e macOS: non sappiamo cosa suona, ma un player in primo piano basta
            return cat == "video"
        if knows_focus:
            # e' un video solo se l'app in primo piano sta davvero riproducendo qualcosa
            f = st.get("focus")
            return cat in ("browser", "video") and media_matches(f["app"] if f else "", st.get("media_playing", []))
        # non sappiamo cosa usi: ci fidiamo solo dei blocchi del salvaschermo con un nome (es. firefox, mpv)
        return bool(st.get("video") and st.get("video_named"))

    def break_due(self):
        """Vero una volta ogni N minuti di lavoro continuo."""
        n = self.cfg["break_reminder_minutes"]
        if n and self.work_minutes() >= n and time.time() - self.last_break_reminder >= n * 60:
            self.last_break_reminder = time.time()
            return True
        return False
