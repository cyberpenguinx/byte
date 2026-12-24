"""La finestra trasparente in cui vive Byte."""

import math
import random
import re
import shutil
import subprocess
import sys
import time

from PySide6.QtCore import QPoint, QPointF, QRect, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QFont, QFontMetrics, QGuiApplication, QPainter, QPen, QRegion
from PySide6.QtWidgets import QApplication, QLineEdit, QMenu, QMessageBox, QSystemTrayIcon, QVBoxLayout, QWidget

from . import accessories
from .assistant import Assistant, parse_duration
from .attention import LINES, Attention
from .autostart import is_enabled as autostart_enabled
from .autostart import set_autostart
from .rules import Rules, rules_file
from .brain import ACTIONS, CALM_ACTIONS, Brain
from .config import Config
from .i18n import LANGUAGES, _, localized_name, set_language
from .watchers import make_watcher
from .llm import LocalLLM
from .skins import effective_skin, list_skins, load_skin, skin_anchors, skin_info
from .sprites import SCALE, SIZE, load_sprites
from .world import World

FPS = 30
DT = 1.0 / FPS

AWAY_SECONDS = 5 * 60  # dopo quanti minuti senza mouse e tastiera sei "via"

DURATIONS = {
    "walk": (3, 8),
    "idle": (2, 5),
    "slide": (1.2, 2.2),
    "wave": (1.5, 2.0),
    "look": (2.5, 4),
}

HEART = [".KK.KK.", "KRRKRRK", "KRRRRRK", ".KRRRK.", "..KRK..", "...K..."]


def ui_scale():
    """4 su schermi normali, 8 su schermi HiDPI al 200%."""
    screen = QGuiApplication.primaryScreen()
    return scale_for_dpi(screen.logicalDotsPerInch()) if screen else SCALE


def scale_for_dpi(dpi):
    return SCALE * max(1, round(dpi / 96))


# suoni e notifiche cambiano da un sistema all'altro: vedi system.py
from . import system  # noqa: E402
from .system import desktop_notification, play_alarm_sound, play_sound  # noqa: E402,F401


def show_on_all_spaces_mac(widget):
    """macOS: Byte su tutte le Scrivanie (Spaces), anche sopra le app a schermo intero."""
    if QGuiApplication.platformName() != "cocoa":
        return  # winId() e' una NSView solo con il plugin cocoa (non nei test "offscreen")
    try:
        import objc
        from AppKit import NSWindowCollectionBehaviorCanJoinAllSpaces, NSWindowCollectionBehaviorFullScreenAuxiliary
        from AppKit import NSWindowCollectionBehaviorStationary
        view = objc.objc_object(c_void_p=int(widget.winId()))
        window = view.window()
        if window is not None:
            window.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces
                                          | NSWindowCollectionBehaviorStationary
                                          | NSWindowCollectionBehaviorFullScreenAuxiliary)
            window.setHidesOnDeactivate_(False)
    except Exception:  # senza pyobjc resta solo sulla Scrivania attuale
        pass


class AskBox(QWidget):
    """Il fumetto in cui scrivi a Byte."""

    def __init__(self, on_submit, k):
        super().__init__(None, Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.on_submit = on_submit
        self.edit = QLineEdit(self)
        self.edit.setPlaceholderText(_("Chiedimi qualcosa… (scrivi «aiuto»)"))
        self.edit.setMinimumWidth(int(320 * k))
        self.edit.setStyleSheet(
            f"QLineEdit {{ background: white; color: #1b1f3b; border: {max(2, int(2 * k))}px solid #1b1f3b;"
            f" border-radius: {int(10 * k)}px; padding: {int(6 * k)}px {int(10 * k)}px; font-weight: bold; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.addWidget(self.edit)
        self.edit.returnPressed.connect(self._submit)

    def _submit(self):
        text = self.edit.text().strip()
        self.close()
        if text:
            self.on_submit(text)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(e)


class _NoWatcher:
    state = {"source": "none", "windows": [], "focus": None, "video": False, "video_app": None,
             "video_named": False, "dnd": False, "idle": None, "locked": False, "media_playing": []}


class BytePet(QWidget):
    def __init__(self, brain=None, config=None, watch_desktop=True):
        super().__init__()
        self.setWindowTitle("Byte")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        if system.IS_MAC:
            self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)  # resta visibile anche se Byte non e' l'app attiva

        self.cfg = config or Config()
        set_language(self.cfg.get("language", "auto"))
        self.brain = brain or Brain()

        # dimensioni (tutto scala con gli schermi HiDPI)
        self.px = ui_scale()
        self.k = self.px / SCALE
        self.S = SIZE * self.px
        # finestra piccola (piu' leggera da spostare); si allarga solo per i fumetti lunghi
        self.base_w = int(max(4 * self.S, 280 * self.k))
        self.base_h = self.S + int(90 * self.k)
        self.max_bubble_w = int(420 * self.k)
        self._fit_key = None
        self._set_window_size(self.base_w, self.base_h)
        self.gravity = 1.1 * self.k

        self.font = QFont()
        self.font.setPointSize(10)
        self.font.setBold(True)
        self._apply_skin()

        # mondo e attenzione
        self.world = World(self._screen_rects(), top_margin=int(120 * self.k))
        app = QGuiApplication.instance()
        app.screenAdded.connect(self._screens_changed)
        app.screenRemoved.connect(self._screens_changed)
        self.watcher = make_watcher(self._screen_rects, self) if watch_desktop else None
        self.attention = Attention(self.cfg, self.watcher or _NoWatcher())
        self.llm = LocalLLM(self.cfg)
        self.llm.line_ready.connect(lambda line: self.say(line, 4, reply=True))
        self.llm.status.connect(self._llm_status)
        self.assistant = Assistant(self.cfg)
        self.assistant.reply.connect(lambda text: self.say(text, self._read_time(text), reply=True))
        self.assistant.alarm.connect(self.on_alarm)
        self.rules = Rules(self, path=rules_file(self.cfg.path.parent),
                           state_path=self.brain.path.parent / "regole_stato.json", parent=self)
        self.rules.message.connect(lambda text: self.say(text, self._read_time(text) + 2, reply=True))
        self.rules.approve_commands.connect(self._approve_commands)
        self.assistant.expired.connect(lambda label, kind: self.rules.fire("timer_scaduto", etichetta=label,
                                                                           tipo_timer=kind))

        # stato
        screen = random.choice(self.world.screens)
        self.fx = random.uniform(screen.left() + self.S, screen.right() - self.S)
        self.fy = float(screen.bottom() + 1)
        self.vx = self.vy = 0.0
        self.airborne = False
        self.dir = random.choice((-1, 1))
        self.state = "idle"
        self.state_left = 2.0
        self.goal_x = None
        self.travel_to = None
        self.ticks = 0
        self.bubble_text = ""
        self.bubble_until = 0.0
        self.hearts = []
        self.sparkles = []
        self._mask_key = None
        self._press_pos = None
        self._drag_offset = QPoint()
        self._last_mode = "normal"
        self._last_reason = ""
        self._last_quiet_move = 0.0
        self._was_hidden_for = None
        self._dropped = False
        self._away_since = None
        self._hops = 0
        self._sleep_tick = 0
        self._alarm_text = None
        self._pending_alarms = []
        self._last_touch = 0.0
        self._nap_checked = 0.0
        self._pet_timer = QTimer(self)
        self._pet_timer.setSingleShot(True)
        self._pet_timer.timeout.connect(self.pet)
        self._ask_box = None

        self._place()
        self.say(_(random.choice(["Ciao! Sono Byte.", "Eccomi!", "Pinguino pronto."])), 3)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.timer.start(int(1000 / FPS))
        QTimer.singleShot(2500, self.rules.start)
        self.tray = None
        if watch_desktop and not system.IS_LINUX:
            self._setup_tray()

    # ---------- avvio ----------
    def _apply_skin(self):
        """Indossa la skin scelta, o quella di stagione se e' il periodo giusto."""
        sid = effective_skin(self.cfg)
        try:
            palette, frames = load_skin(sid)
        except ValueError as e:
            print(f"Byte: skin '{sid}' non valida: {e}", file=sys.stderr)
            if sid == self.cfg["skin"]:
                self.cfg["skin"] = "byte"
            sid = "byte"
            palette, frames = load_skin(sid)
        self.worn_accessories = accessories.worn(self.cfg)
        frames, palette = accessories.dress(frames, palette, skin_anchors(sid), self.worn_accessories)
        self.sprites = load_sprites(self.px, palette, frames)
        self.anchors = skin_anchors(sid)
        self.palette = palette
        self.worn_skin = sid
        self._mask_key = None

    def _screen_rects(self):
        return [s.availableGeometry() for s in QGuiApplication.screens()]

    def _screens_changed(self, *_):
        self.world.set_screens(self._screen_rects())
        if not self.world.inside(self.fx, self.fy):
            self._respawn()

    def show_everywhere(self):
        """Mostra Byte e lo mette su tutti gli spazi di lavoro (X11/XWayland, macOS)."""
        self.show()
        if system.IS_MAC:
            show_on_all_spaces_mac(self)
        if QGuiApplication.platformName() == "xcb" and shutil.which("xprop"):
            subprocess.Popen(["xprop", "-id", str(int(self.winId())), "-f", "_NET_WM_DESKTOP", "32c",
                              "-set", "_NET_WM_DESKTOP", "0xFFFFFFFF"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _setup_tray(self):
        """Windows e macOS: un'icona nella barra (Byte non sta nella barra delle applicazioni ne' nel Dock)."""
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(QIcon(self.sprites[("idle", 1)]), self)
        tray.setToolTip("Byte")
        menu = QMenu()
        menu.aboutToShow.connect(lambda: self._fill_tray_menu(menu))
        self._fill_tray_menu(menu)
        tray.setContextMenu(menu)
        tray.activated.connect(lambda reason: self.bring_back() if reason == QSystemTrayIcon.Trigger else None)
        tray.show()
        self.tray, self._tray_menu = tray, menu
        system.tray_icon = tray

    def _fill_tray_menu(self, menu):
        menu.clear()  # rifatto ogni volta: cosi' segue la lingua scelta
        menu.addAction(_("Chiedi a Byte…"), self.open_ask)
        menu.addAction(_("Dov'è Byte? (fallo tornare)"), self.bring_back)
        menu.addSeparator()
        menu.addAction(_("Cosa vedi?"), self.show_status)
        menu.addAction(_("Esci"), QGuiApplication.instance().quit)

    def bring_back(self):
        """Fa tornare Byte sullo schermo principale (dall'icona nella barra)."""
        if self.attention.focus_session_left() > 0:
            self.stop_focus()
        screen = QGuiApplication.primaryScreen().availableGeometry()
        if not self.isVisible():
            self._respawn(screen, screen.center().x(), on_ground=True)
            self.show_everywhere()
        else:
            self._start_travel(screen=screen, x=screen.center().x(), on_ground=True)
        self.say(_("Eccomi!"), 2, reply=True)

    # ---------- utilita' ----------
    def say(self, text, seconds=3.0, reply=False):
        """reply=True: risponde a qualcosa che hai fatto tu. Le altre frasi sono spontanee."""
        if not reply and (self.cfg["talk_only_when_touched"] or self.attention.mode != "normal"):
            return
        self.bubble_text = text
        self.bubble_until = time.time() + seconds

    def _set_window_size(self, w, h):
        self.win_w, self.win_h = w, h
        self.sprite_x = (w - self.S) // 2
        self.sprite_y = h - self.S
        self.resize(w, h)
        self._mask_key = None

    def _fit_window(self):
        """Allarga la finestra solo quando serve per il fumetto, poi torna piccola."""
        visible = self._bubble_visible()
        key = (visible, self.bubble_text if visible else "")
        if key == self._fit_key:
            return
        self._fit_key = key
        w, h = self.base_w, self.base_h
        if visible:
            br = self._bubble_text_rect()
            w = max(w, br.width() + int(20 * self.k) + 8)
            h = max(h, self.S + br.height() + int(40 * self.k))
        if (w, h) != (self.win_w, self.win_h):
            self._set_window_size(w, h)
            self._place()

    def set_state(self, state, seconds):
        if state == "sleep" and self.state != "sleep":
            self._sleep_tick = self.ticks
        self.state = state
        self.state_left = seconds

    def current_screen(self):
        return self.world.screen_at(self.fx, self.fy - 1) or self.world.screens[0]

    def _place(self):
        self.move(int(self.fx - self.win_w / 2), int(self.fy - self.win_h))

    def _respawn(self, screen=None, x=None, on_ground=False):
        screen = screen or random.choice(self.world.screens)
        self.fx = x if x is not None else random.uniform(screen.left() + self.S, screen.right() - self.S)
        self.vx, self.vy = 0.0, 0.0
        if on_ground:
            self.fy = float(screen.bottom() + 1)
            self.airborne = False
            self.state = "idle"
            self.state_left = 1.0
        else:
            self.fy = float(screen.top() + self.S)
            self.airborne = True
            self.state = "air"

    @staticmethod
    def _read_time(text):
        return max(3.0, min(15.0, len(text) / 12))

    # ---------- decisioni ----------
    def next_state(self):
        quiet = self.attention.mode == "quiet"
        if self._alarm_text:
            self._hops = 1
            self._hop()
            return
        napping = self.attention.mode == "nap"
        if self.state == "sleep" and (self.brain.energy < 95 or self._away_since is not None or napping):
            self.state_left = 5
            return
        if napping:
            self.set_state("sleep", 30)
            return
        if self.state == "sleep":
            self.say(_("Ah, che bella dormita!"), 3)
        elif self.brain.should_sleep() or (quiet and random.random() < 0.3):
            self.set_state("sleep", 30)
            self.say(_("Zzz..."), 2)
            self.brain.on_nap()
            return

        self.goal_x = None
        action = self.brain.choose_action(CALM_ACTIONS if quiet else ACTIONS)
        if action == "climb" and not self._start_climb():
            action = "walk"
        if action == "travel" and not self._start_travel():
            action = "walk"
        if action in ("climb", "travel"):
            return
        lo, hi = DURATIONS[action]
        self.set_state(action, random.uniform(lo, hi))
        if action in ("walk", "slide") and random.random() < 0.4:
            self.dir *= -1
        if action == "wave":
            self.say(_(random.choice(["Ehi!", "Ciao ciao!", "Guardami!"])), 2)

    def _chatter(self):
        """Una frase in risposta a una coccola: dall'IA locale, sull'app che usi o sull'umore."""
        cat = self.attention.focused_category()
        if self.llm.enabled:
            traits = self.brain.mem["traits"]
            mood = "assonnato" if self.brain.energy < 30 else ("affettuoso" if traits["affetto"] > 0.6 else "curioso")
            self.llm.ask(mood, "ricevendo una coccola", self.attention.focused_app())
        elif cat in LINES and random.random() < 0.4:
            self.say(_(random.choice(LINES[cat])), 3, reply=True)
        else:
            self.say(random.choice([_("Ihih!"), _("Ancora!"), "<3", self.brain.mood_line()]), 3, reply=True)

    def _start_climb(self):
        options = self.world.climbable(self.fx, self.fy, self.S * 4, self.S * 3)
        if not options:
            return False
        plat, tx = random.choice(options)
        self._jump_to(tx, plat.y)
        return True

    def _jump_to(self, tx, ty):
        g = self.gravity
        extra = self.S * 0.4
        vy0 = -math.sqrt(2 * g * (self.fy - ty + extra))
        t_up = -vy0 / g
        t_down = math.sqrt(2 * extra / g)
        self.vx = (tx - self.fx) / (t_up + t_down)
        self.vy = vy0
        self.dir = 1 if tx >= self.fx else -1
        self.airborne = True
        self.set_state("air", 0)

    def _start_travel(self, avoid=None, screen=None, x=None, on_ground=False):
        if screen is None:
            here = self.current_screen()
            others = [s for s in self.world.other_screens(here) if s != avoid]
            if not others:
                return False
            screen = random.choice(others)
        self.travel_to = (screen, x, on_ground)
        self._sparkle_burst()
        self.set_state("poof", 0.45)
        return True

    def _sparkle_burst(self):
        for _i in range(10):
            a = random.uniform(0, 2 * math.pi)
            sp = random.uniform(2, 5) * self.k
            self.sparkles.append([self.win_w / 2, self.sprite_y + self.S / 2, math.cos(a) * sp, math.sin(a) * sp, 18])

    # ---------- attenzione: farsi da parte ----------
    def _check_attention(self):
        if self.watcher:
            self.world.set_windows(self.watcher.state["windows"])
            self._check_presence()
        prev, prev_reason = self._last_mode, self._last_reason
        mode = self.attention.update()
        if mode == "nap" and self._nap_must_hide():
            mode = self.attention.mode = "hidden"
        self._last_mode, self._last_reason = mode, self.attention.reason
        if prev in ("nap", "hidden") and mode not in ("nap", "hidden") and "concentrazione" in prev_reason:
            self._was_hidden_for = None
            QTimer.singleShot(800, lambda: self.say(_("Pausa! Alzati, bevi un po' d'acqua."), 6, reply=True))

        if mode == "hidden" and self.isVisible():
            self._was_hidden_for = self.attention.reason
            self.hide()
            return
        if mode != "hidden" and not self.isVisible():
            self._reappear()
            return
        if mode == "quiet":
            if prev != "quiet":
                self.bubble_until = 0
                if self.state in ("slide", "wave"):
                    self.set_state("idle", 2)
            self._move_out_of_the_way()
        if mode == "nap":
            if prev != "nap" and not self._alarm_text:
                self.bubble_until = 0
            self._go_nap()
        elif prev == "nap" and self.state == "sleep":
            self.set_state("idle", 2)  # hai finito (video chiuso, Non disturbare spento...): si sveglia

    def _nap_must_hide(self):
        """Un'app a schermo intero e nessun altro schermo libero: dormirebbe sopra il tuo video."""
        f = self.watcher.state.get("focus") if self.watcher else None
        if not f or not f.get("fullscreen"):
            return False
        return not [s for s in self.world.screens if s != f.get("monitor")]

    # ---------- Non disturbare: pisolino in un angolo ----------
    def nap_spot(self):
        """Lo schermo e l'angolo in cui da' meno fastidio."""
        focus = self.watcher.state.get("focus") if self.watcher else None
        focus_mon = focus.get("monitor") if focus else None
        screens = self.world.screens
        free = [s for s in screens if s != focus_mon]
        screen = (free or screens)[0] if free or screens else self.current_screen()
        if self.current_screen() in free:
            screen = self.current_screen()  # e' gia' su uno schermo libero: resta li'
        margin = self.S * 0.7
        if focus and screen == focus_mon:
            # sullo stesso schermo della finestra attiva: dal lato opposto
            left_side = focus["rect"].center().x() > screen.center().x()
        else:
            left_side = False
        x = screen.left() + margin if left_side else screen.right() - margin
        return screen, x

    def _go_nap(self):
        if self._alarm_text or self.state in ("air", "poof", "dragged"):
            return
        if time.time() - self._last_touch < 20:
            return  # l'hai appena toccato: lascialo sveglio un attimo
        if time.time() - self._nap_checked < 10 and self.state == "sleep":
            return
        self._nap_checked = time.time()
        screen, x = self.nap_spot()
        here = self.current_screen()
        if here != screen or abs(self.fx - x) > self.S or self.fy != screen.bottom() + 1:
            self._start_travel(screen=screen, x=x, on_ground=True)
        elif self.state != "sleep":
            self.dir = -1 if x > screen.center().x() else 1
            self.set_state("sleep", 60)

    # ---------- assistente ----------
    def open_ask(self):
        self._last_touch = time.time()
        if self._alarm_text:
            self.dismiss_alarm()
        if self.state == "sleep":
            self.set_state("idle", 3)
        if self._ask_box is not None:
            self._ask_box.close()
        box = AskBox(self.ask, self.k)
        box.adjustSize()
        g = self.geometry()
        box.move(g.x() + (self.win_w - box.width()) // 2, g.y() + self.sprite_y - box.height() - int(16 * self.k))
        box.destroyed.connect(lambda *_: setattr(self, "_ask_box", None))
        self._ask_box = box
        box.show()
        box.activateWindow()
        box.edit.setFocus()

    def ask(self, text):
        self._last_touch = time.time()
        before = (self.bubble_text, self.bubble_until)
        if self.rules.fire("frase", testo=text):
            if (self.bubble_text, self.bubble_until) == before:
                self.say(_("Fatto!"), 2, reply=True)  # la regola non dice niente: almeno conferma
            self.set_state("happy", 1.0)
            return
        answer = self.focus_reply(text)
        if answer is None:
            answer = self.assistant.handle(text)
        if answer is None:
            self.say(_("Ci penso..."), 20, reply=True)
        else:
            self.say(answer, self._read_time(answer), reply=True)
            self.set_state("happy", 1.0)

    # ---------- concentrazione: quanto manca? ----------
    def focus_status(self):
        left = self.attention.focus_session_left()
        if left <= 0:
            return None
        until = time.strftime("%H:%M", time.localtime(self.attention.focus_session_until))
        mins = math.ceil(left / 60)
        if left < 60:
            text = _("Concentrazione: manca meno di un minuto (fino alle {until}).", until=until)
        elif mins == 1:
            text = _("Concentrazione: manca 1 minuto (fino alle {until}).", until=until)
        else:
            text = _("Concentrazione: mancano {n} minuti (fino alle {until}).", n=mins, until=until)
        return text

    def focus_menu_status(self):
        """La riga corta per il menu: «Mancano 12 minuti (fino alle 11:36)»."""
        left = self.attention.focus_session_left()
        until = time.strftime("%H:%M", time.localtime(self.attention.focus_session_until))
        return _("Mancano {n} minuti (fino alle {until})", n=max(1, math.ceil(left / 60)), until=until)

    def focus_reply(self, text):
        """Le frasi sulla concentrazione: «quanto manca?», «concentrazione 50», «basta concentrazione»."""
        t = " ".join(re.sub(r"[^\w\s']", " ", text.lower()).split())
        about_focus = re.search(r"\bconcentra\w*|\bfocus\w*", t)
        active = self.attention.focus_session_left() > 0
        if about_focus and re.search(r"\b(basta|stop|ferma\w*|termina\w*|finisci|interrompi|annulla|smetti|esci|fine|"
                                     r"end|cancel|quit|finish|done|enough)\b", t):
            if not active:
                return _("Non c'è nessuna concentrazione in corso.")
            self.stop_focus()
            return _("Concentrazione finita prima. Va bene così!")
        if about_focus:
            secs, _rest = parse_duration(t)
            number = re.search(r"\b(\d{1,3})\b", t)
            minutes = int(secs // 60) if secs else (int(number.group(1)) if number else None)
            if minutes is None and active:
                return self.focus_status()
            minutes = max(1, min(minutes or 25, 240))
            self.start_focus(minutes, quiet=True)
            return _("Concentrazione di {n} minuti partita: dormo nel mio angolo e ti chiamo per la pausa.", n=minutes)
        if active and re.search(r"\bquanto manca\b|\bquanto tempo\b|\bpausa\b|\bhow (long|much time)\b|"
                                r"\btime left\b|\bbreak\b", t):
            timers = self.assistant.pending()
            extra = "\n" + self.assistant.handle("quanto manca") if timers else ""
            return self.focus_status() + extra
        return None

    def on_alarm(self, text):
        if self.cfg.get("timer_sound", True):
            play_alarm_sound()
        if not self.isVisible():
            desktop_notification("Byte", text)
            self._pending_alarms.append(text)
            return
        self._ring(text)

    def _ring(self, text):
        self._alarm_text = text
        self.bubble_text, self.bubble_until = text, time.time() + 600
        if self.attention.mode == "nap" or self.state in ("air", "poof", "dragged"):
            self.set_state("alarm", 0.5)
            return
        # corre sullo schermo dove stai lavorando
        focus_mon = self.attention.focused_monitor()
        if focus_mon is not None and focus_mon != self.current_screen():
            self._start_travel(screen=focus_mon, x=focus_mon.center().x(), on_ground=True)
        else:
            self.set_state("alarm", 0.5)

    def dismiss_alarm(self):
        self._alarm_text = None
        self._hops = 0
        self.say(_("Ok!"), 1.5, reply=True)
        if self._pending_alarms:
            QTimer.singleShot(1800, lambda: self._ring(self._pending_alarms.pop(0)) if self._pending_alarms else None)

    # ---------- ti accorgi quando torno? ----------
    def _check_presence(self):
        st = self.watcher.state
        idle, locked = st.get("idle"), st.get("locked")
        if idle is None and not locked:
            return
        now = time.time()
        away = locked or (idle is not None and idle >= AWAY_SECONDS)
        if away and self._away_since is None:
            self._away_since = now - (idle or 0)
            if self.isVisible() and self.state not in ("air", "poof", "dragged"):
                self.set_state("sleep", 60)  # ti aspetta dormendo
            self.rules.fire("vai_via")
        elif not away and self._away_since is not None and (idle is None or idle < 3):
            minutes = (now - self._away_since) / 60
            self._away_since = None
            self.brain.on_return(minutes)
            self.rules.fire("torni", minuti=minutes)
            if self.isVisible() and self.attention.mode != "nap":
                self.welcome(minutes)

    def welcome(self, minutes):
        """Sei tornato! Si sveglia e salta di gioia (senza parlare)."""
        if self.state in ("air", "poof", "dragged"):
            return
        here = self.current_screen()
        self.dir = 1 if here.center().x() > self.fx else -1
        self._hops = 1 if minutes < 30 else 3
        self._hop()

    def _hop(self):
        self.hearts.append([self.sprite_x + random.randint(0, int(40 * self.k)), self.sprite_y - int(10 * self.k), 40])
        tx = self.fx + self.dir * self.S * 0.25
        if not self.world.support(tx, self.fy):
            tx = self.fx
        self._jump_to(tx, self.fy)

    def _reappear(self):
        was = self._was_hidden_for or ""
        self._was_hidden_for = None
        # se possibile riappare lontano dalla finestra su cui lavori
        focus_mon = self.attention.focused_monitor()
        choices = [s for s in self.world.screens if s != focus_mon] or self.world.screens
        if self.attention.mode == "nap":
            screen, x = self.nap_spot()
            self._respawn(screen, x, on_ground=True)
            self.set_state("sleep", 60)
        else:
            self._respawn(random.choice(choices))
        self.show_everywhere()
        if self._pending_alarms:
            QTimer.singleShot(1500, lambda: self._ring(self._pending_alarms.pop(0)) if self._pending_alarms else None)
        if "concentrazione" in was:
            self.say(_("Pausa! Alzati, bevi un po' d'acqua."), 6)

    def _move_out_of_the_way(self):
        """In modalita' tranquilla Byte non sta vicino a quello che stai facendo."""
        if time.time() - self._last_quiet_move < 10 or self.state in ("air", "poof", "dragged"):
            return
        self._last_quiet_move = time.time()
        focus = self.watcher.state.get("focus") if self.watcher else None
        if not focus:
            return
        here = self.current_screen()
        focus_mon = focus.get("monitor")
        if focus_mon is not None and focus_mon == here and len(self.world.screens) > 1:
            self._start_travel(avoid=focus_mon)
            return
        if focus["rect"].intersects(self.geometry()):
            # va nell'angolo piu' lontano dalla finestra attiva
            fr = focus["rect"]
            self.goal_x = here.left() + self.S if fr.center().x() > here.center().x() else here.right() - self.S
            self.dir = 1 if self.goal_x > self.fx else -1
            self.set_state("walk", 20)

    def _every_minute(self):
        if effective_skin(self.cfg) != self.worn_skin or accessories.worn(self.cfg) != self.worn_accessories:
            self._apply_skin()  # e' arrivato (o finito) Natale
        app = self.attention.focused_app()
        if app:
            self.brain.on_app_minute(app)
        if self.attention.break_due() and self.attention.mode != "hidden":
            mins = int(self.attention.work_minutes())
            self.say(_("Lavori da {mins} minuti: facciamo una pausa?", mins=mins), 6)
        self.brain.save()

    # ---------- ciclo principale ----------
    def step(self):
        self.ticks += 1
        if self.ticks % FPS == 1:
            self._check_attention()
        if self.ticks % (FPS * 60) == 0:
            self._every_minute()
        if not self.isVisible():
            self.brain.tick(DT, True)  # mentre e' nascosto si riposa
            return

        self.brain.tick(DT, self.state == "sleep")
        quiet = self.attention.mode == "quiet"

        if self.state == "dragged":
            pass
        elif self.state == "poof":
            self.state_left -= DT
            if self.state_left <= 0 and self.travel_to is not None:
                screen, x, on_ground = self.travel_to
                self._respawn(screen, x, on_ground)
                self.travel_to = None
                if on_ground and self._alarm_text:
                    self.set_state("alarm", 0.5)
                elif on_ground and self.attention.mode == "nap":
                    self.set_state("sleep", 60)
                self._sparkle_burst()
                self.say(_(random.choice(["Tadaa!", "Eccomi qui!", "Schermo nuovo!"])), 2)
        elif self.airborne:
            self._fly()
        else:
            self._walk(quiet)

        for h in self.hearts:
            h[1] -= 1.2 * self.k
            h[2] -= 1
        self.hearts = [h for h in self.hearts if h[2] > 0]
        for s in self.sparkles:
            s[0] += s[2]
            s[1] += s[3]
            s[4] -= 1
        self.sparkles = [s for s in self.sparkles if s[4] > 0]

        self._fit_window()
        self._place()
        self._update_mask()
        self.update()

    def _walk(self, quiet):
        speed = {"walk": 1.6, "slide": 5.0}.get(self.state, 0.0) * self.k * (0.5 if quiet else 1.0)
        if self.goal_x is not None and self.state == "walk":
            self.dir = 1 if self.goal_x > self.fx else -1
            if abs(self.goal_x - self.fx) < speed + 1:
                self.goal_x = None
                self.set_state("sleep" if quiet else "idle", 30 if quiet else 2)
                speed = 0
        if speed:
            nx = self.fx + self.dir * speed
            if not self.world.inside(nx, self.fy):
                self.dir *= -1          # bordo del desktop: si gira
                self.goal_x = None
            else:
                self.fx = nx
        elif self.state == "look" and self.ticks % 25 == 0:
            self.dir *= -1
        if self.world.support(self.fx, self.fy) is None:
            # oltre il bordo di una finestra, o su uno schermo piu' in basso: cade
            self.airborne = True
            self.vx = self.dir * speed * 0.6
            self.vy = 0.0
            self.set_state("air", 0)
            return
        self.state_left -= DT
        if self.state_left <= 0:
            self.next_state()

    def _fly(self):
        self.vy += self.gravity
        nx, ny = self.fx + self.vx, self.fy + self.vy
        if not self.world.inside(nx, min(ny, self.fy)):
            nx, self.vx = self.fx, 0.0
        land = self.world.landing(nx, self.fy, ny) if self.vy > 0 else None
        if land:
            hard = self.vy > 25 * self.k
            self.fx, self.fy = nx, float(land.y)
            self.vx = self.vy = 0.0
            self.airborne = False
            dropped, self._dropped = self._dropped, False
            if hard:
                self.say(_(random.choice(["Ahi!", "Atterraggio perfetto.", "Uff!"])), 2, reply=dropped)
            elif land.kind == "window":
                self.say(_(random.choice(["Che vista da quassù!", "Sopra la finestra!", "Hop!"])), 2, reply=dropped)
            self.set_state("idle", 1.5)
            if self._hops > 0:
                self._hops -= 1
                if self._hops > 0:
                    self._hop()
                elif self._alarm_text:
                    self.set_state("alarm", 2.0)
                    self.bubble_text, self.bubble_until = self._alarm_text, time.time() + 600
                else:
                    self.set_state("wave", 1.5)
            return
        self.fx, self.fy = nx, ny
        lowest = max(s.bottom() for s in self.world.screens)
        if self.fy > lowest + self.S * 3:
            self._respawn()

    def current_frame(self):
        s, t = self.state, self.ticks
        if s == "walk":
            return "walk1" if (t // 6) % 2 else "walk2"
        if s == "sleep":
            slept = t - self._sleep_tick
            if slept < FPS:  # prima si appisola in piedi, poi si sdraia
                return "sleep"
            return "back2" if (slept // 40) % 2 else "back1"  # respira
        if s in ("slide", "dragged"):
            return s
        if s == "air":
            return "happy" if self.vy < 0 else "dragged"
        if s in ("happy", "poof"):
            return "happy"
        if s in ("wave", "alarm"):
            return "happy" if (t // 8) % 2 else "idle"
        return "blink" if t % 100 < 5 else "idle"

    # ---------- disegno ----------
    def _bubble_flags(self):
        multiline = "\n" in self.bubble_text
        return (Qt.AlignLeft | Qt.AlignVCenter if multiline else Qt.AlignCenter) | Qt.TextWordWrap

    def _bubble_text_rect(self):
        fm = QFontMetrics(self.font)
        max_text_w = self.max_bubble_w - 8 - int(20 * self.k)
        return fm.boundingRect(QRect(0, 0, max_text_w, 10000), self._bubble_flags(), self.bubble_text)

    def _bubble_rect(self):
        pad = int(20 * self.k)
        br = self._bubble_text_rect()
        w = min(br.width() + pad, self.win_w - 4)
        h = min(br.height(), self.sprite_y - int(30 * self.k)) + int(12 * self.k)
        return QRect((self.win_w - w) // 2, self.sprite_y - h - int(14 * self.k), w, h)

    def _bubble_visible(self):
        return bool(self.bubble_text) and time.time() < self.bubble_until

    def _update_mask(self):
        """Solo i pixel di Byte (e del fumetto) catturano il mouse."""
        frame = self.current_frame()
        effects = (self.state in ("sleep", "poof", "slide") or bool(self.hearts) or bool(self.sparkles)
                   or self.attention.focus_session_left() > 0)
        bubble = self._bubble_visible()
        key = (frame, self.dir, effects, bubble, self.bubble_text)
        if key == self._mask_key:
            return
        self._mask_key = key
        pix = self.sprites[(frame, self.dir)]
        region = QRegion(pix.mask()).translated(self.sprite_x, self.sprite_y)
        if bubble:
            region = region.united(QRegion(self._bubble_rect().adjusted(-2, -2, 2, int(12 * self.k))))
        if effects:
            region = region.united(QRegion(0, 0, self.win_w, self.sprite_y + self.S // 2))
            region = region.united(QRegion(self.sprite_x - self.S // 2, self.sprite_y, 2 * self.S, self.S))
        self.setMask(region)

    def _mouth(self):
        mx, my = self.anchors.get("back1", {}).get("mouth", [13, 8])
        x = (mx + 0.5) * self.px
        if self.dir < 0:
            x = self.S - x
        return self.sprite_x + x, self.sprite_y + my * self.px

    def _draw_focus_bar(self, p):
        """Una barretta in pixel art che si svuota: quanto manca alla fine della concentrazione."""
        u = self.px
        cells = 8
        frac = max(0.0, min(1.0, self.attention.focus_session_progress()))
        # dal lato opposto al becco, cosi' non si scontra con la bollicina
        col = 0 if self.dir > 0 else 16 - cells
        x, y = self.sprite_x + col * u, self.sprite_y + 4 * u
        p.fillRect(x, y, cells * u, 3 * u, QColor("#1b1f3b"))
        p.fillRect(x + u // 2, y + u // 2, cells * u - u, 2 * u, QColor("#e8eef6"))
        fill = int((cells * u - u) * frac)
        color = "#f5c542" if self.attention.focus_session_left() < 5 * 60 else "#5aa9e6"
        if fill > 0:
            p.fillRect(x + u // 2, y + u // 2, fill, 2 * u, QColor(color))

    def _draw_snore_bubble(self, p):
        """La bollicina che si gonfia dal becco e scoppia."""
        cycle = 110
        t = (self.ticks - self._sleep_tick - FPS) % cycle
        mx, my = self._mouth()
        unit = self.px
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        if t < 80:  # si gonfia (e respira un po')
            r = unit * (0.6 + 3.4 * (t / 80) ** 0.8)
            r *= 1 + 0.04 * math.sin(t / 4)
            cx, cy = mx + self.dir * r * 0.35, my - r * 0.9
            p.setPen(QPen(QColor(120, 170, 215, 230), max(2, int(self.k * 1.5))))
            p.setBrush(QColor(200, 230, 255, 110))
            p.drawEllipse(QPointF(cx, cy), r, r)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 220))
            p.drawEllipse(QPointF(cx - r * 0.35, cy - r * 0.35), r * 0.22, r * 0.22)
        elif t < 92:  # pop!
            f = (t - 80) / 12
            r = unit * 4
            cx, cy = mx + self.dir * r * 0.35, my - r * 0.9
            c = QColor(120, 170, 215)
            c.setAlpha(int(255 * (1 - f)))
            p.setPen(QPen(c, max(2, int(self.k * 1.5))))
            for i in range(8):
                a = i * math.pi / 4
                d0, d1 = r * (0.7 + 0.6 * f), r * (1.0 + 0.8 * f)
                p.drawLine(QPointF(cx + math.cos(a) * d0, cy + math.sin(a) * d0),
                           QPointF(cx + math.cos(a) * d1, cy + math.sin(a) * d1))
        p.restore()

    def paintEvent(self, _event):
        p = QPainter(self)
        k, S = self.k, self.S
        pix = self.sprites[(self.current_frame(), self.dir)]
        if self.state == "poof":
            # si rimpicciolisce e sparisce
            f = max(0.05, self.state_left / 0.45)
            size = int(S * f)
            p.drawPixmap(QRect(self.sprite_x + (S - size) // 2, self.sprite_y + S - size, size, size), pix)
        else:
            bob = -int(2 * k) if self.state == "walk" and (self.ticks // 6) % 2 else 0
            p.drawPixmap(self.sprite_x, self.sprite_y + bob, pix)

        if self.state == "slide":
            p.setPen(QPen(QColor("#9fb4d8"), int(3 * k)))
            tail = self.sprite_x + (0 if self.dir > 0 else S)
            for i, dy in enumerate((-14, -6, 2)):
                x0 = tail - self.dir * int((6 + i * 4) * k)
                y0 = self.sprite_y + S + int((dy - 8) * k)
                p.drawLine(x0, y0, x0 - self.dir * int(14 * k), y0)

        if self.state == "sleep" and self.current_frame().startswith("back"):
            self._draw_snore_bubble(p)
        if self.attention.focus_session_left() > 0:
            self._draw_focus_bar(p)
        elif self.state == "sleep":
            p.setFont(self.font)
            p.setPen(QColor(self.palette.get("B", "#22232b")))
            for i in range(3):
                phase = (self.ticks + i * 30) % 90
                zx = self.sprite_x + S - int(10 * k) + int((phase // 6 + i * 6) * k)
                zy = self.sprite_y + int((4 - phase // 2) * k)
                p.drawText(zx, zy, "z" if i < 2 else "Z")

        for sx, sy, _vx, _vy, life in self.sparkles:
            c = QColor("#ffd34d")
            c.setAlpha(min(255, life * 20))
            d = int(4 * k)
            p.fillRect(int(sx), int(sy), d, d, c)

        if self._bubble_visible():
            r = self._bubble_rect()
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor("#1b1f3b"), max(2, int(2 * k))))
            p.setBrush(QColor("#ffffff"))
            p.drawRoundedRect(r, 8 * k, 8 * k)
            cx = self.win_w // 2
            t = int(6 * k)
            p.drawPolygon([QPoint(cx - t, r.bottom()), QPoint(cx + t, r.bottom()),
                           QPoint(cx, r.bottom() + int(10 * k))])
            p.setPen(Qt.NoPen)
            p.drawRect(cx - t + 1, r.bottom() - int(2 * k), 2 * t - 2, int(3 * k))
            p.setPen(QColor("#1b1f3b"))
            p.setFont(self.font)
            p.drawText(r.adjusted(int(10 * k), 0, -int(10 * k), 0), self._bubble_flags(), self.bubble_text)

        hp = int(3 * k)
        for hx, hy, _life in self.hearts:
            for ry, row in enumerate(HEART):
                for rx, ch in enumerate(row):
                    if ch != ".":
                        p.fillRect(int(hx) + rx * hp, int(hy) + ry * hp, hp, hp,
                                   QColor("#1b1f3b" if ch == "K" else "#e2463f"))
        p.end()

    # ---------- mouse ----------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._press_pos = e.globalPosition().toPoint()
            self._drag_offset = self._press_pos - QPoint(int(self.fx), int(self.fy))

    def mouseMoveEvent(self, e):
        if self._press_pos is None:
            return
        pos = e.globalPosition().toPoint()
        if self.state != "dragged" and (pos - self._press_pos).manhattanLength() > 5:
            self.brain.on_drag()
            self.airborne = False
            self.goal_x = None
            self.set_state("dragged", 0)
            self.say(_(random.choice(["Ehi! Dove mi porti?", "Wiii!", "Mettimi giù!"])), 2, reply=True)
        if self.state == "dragged":
            feet = pos - self._drag_offset
            if self.world.inside(feet.x(), feet.y()):
                self.fx, self.fy = float(feet.x()), float(feet.y())
                self._fit_window()
                self._place()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or self._press_pos is None:
            return
        self._press_pos = None
        self._last_touch = time.time()
        if self.state == "dragged":
            self._dropped = True
            self.airborne = True
            self.vx = self.vy = 0.0
            self.set_state("air", 0)
        elif self._alarm_text:
            self.dismiss_alarm()
        else:
            # aspetta un attimo: se arriva il secondo click e' un doppio click
            self._pet_timer.start(QApplication.doubleClickInterval())

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._pet_timer.stop()
            self._press_pos = None
            self.open_ask()

    def pet(self):
        self._last_touch = time.time()
        if self._alarm_text:
            self.dismiss_alarm()
            return
        if self.state == "sleep" and self.focus_status():
            self.say(self.focus_status(), 4, reply=True)  # non si sveglia: la concentrazione continua
            return
        if self.state == "sleep":
            self.set_state("idle", 2)
            self.say(_("Mmh? Ah, ciao!"), 2, reply=True)
            return
        if self.state in ("air", "poof"):
            return
        self.brain.on_pet()
        self.set_state("happy", 1.5)
        if self.rules.fire("click"):
            self.hearts.append([self.sprite_x + random.randint(int(10 * self.k), int(40 * self.k)),
                                self.sprite_y - int(10 * self.k), 40])
            return
        self.hearts.append([self.sprite_x + random.randint(int(10 * self.k), int(40 * self.k)),
                            self.sprite_y - int(10 * self.k), 40])
        if random.random() < 0.35:
            self._chatter()

    # ---------- menu ----------
    def contextMenuEvent(self, e):
        menu = QMenu(self)
        menu.addAction(_("Chiedi a Byte… (doppio click)"), self.open_ask)
        menu.addAction(_("Accarezza"), self.pet)
        menu.addAction(_("Fai un pisolino"), lambda: (self.set_state("sleep", 30), self.say(_("Zzz..."), 2, reply=True)))
        if len(self.world.screens) > 1:
            menu.addAction(_("Vai su un altro schermo"), self._start_travel)

        focus = menu.addMenu(_("Concentrazione"))
        if self.attention.focus_session_left() > 0:
            info = focus.addAction(self.focus_menu_status())
            info.setEnabled(False)
            focus.addAction(_("Termina adesso"), self.stop_focus)
        else:
            for mins in (25, 50, 90):
                focus.addAction(_("{n} minuti (dormo in un angolo e ti chiamo per la pausa)", n=mins),
                                lambda m=mins: self.start_focus(m))

        skins = menu.addMenu(_("Skin"))
        group = QActionGroup(skins)
        for sid, name in list_skins().items():
            a = QAction(name, skins, checkable=True, checked=(sid == self.cfg["skin"]))
            a.triggered.connect(lambda _checked=False, s=sid: self.set_skin(s))
            group.addAction(a)
            skins.addAction(a)

        acc_menu = menu.addMenu(_("Accessori"))
        choices = self.cfg.setdefault("accessories", {})
        for slot, slot_name in accessories.SLOTS.items():
            sub = acc_menu.addMenu(_(slot_name))
            grp = QActionGroup(sub)
            current = choices.get(slot)
            items = [(None, _("Automatico (vestiti di stagione)")), ("none", _("Niente"))]
            items += list(accessories.available(slot).items())
            for aid, name in items:
                act = QAction(name, sub, checkable=True, checked=(aid == current))
                act.triggered.connect(lambda _checked=False, s=slot, a=aid: self.set_accessory(s, a))
                grp.addAction(act)
                sub.addAction(act)

        opts = menu.addMenu(_("Impostazioni"))
        for key, label in (("hide_on_video", "Fatti da parte durante i video"),
                           ("hide_on_fullscreen", "Fatti da parte con le app a schermo intero"),
                           ("hide_on_dnd", "Fatti da parte con «Non disturbare»"),
                           ("quiet_while_working", "Fatti da parte mentre lavoro"),
                           ("nap_instead_of_hiding", "Quando ti fai da parte, dormi in un angolo (se no sparisci)"),
                           ("talk_only_when_touched", "Parla solo quando interagisco con te"),
                           ("seasonal_skins", "Vestiti di stagione (Natale, Halloween)"),
                           ("timer_sound", "Suono quando scade un timer")):
            a = QAction(_(label), opts, checkable=True, checked=bool(self.cfg[key]))
            a.triggered.connect(lambda on, k=key: self._set_option(k, on))
            opts.addAction(a)
        opts.addSeparator()
        a = QAction(_("Frasi con IA locale (Ollama)"), opts, checkable=True, checked=self.llm.enabled)
        a.triggered.connect(self._toggle_llm)
        opts.addAction(a)
        a = QAction(_("Avvia all'accesso"), opts, checkable=True, checked=autostart_enabled())
        a.triggered.connect(self._toggle_autostart)
        opts.addAction(a)
        opts.addSeparator()
        lang_menu = opts.addMenu(_("Lingua") + " / Language")
        lgroup = QActionGroup(lang_menu)
        for code, name in LANGUAGES.items():
            act = QAction(name or _("Automatica (come il sistema)"), lang_menu, checkable=True,
                          checked=(self.cfg.get("language", "auto") == code))
            act.triggered.connect(lambda _checked=False, c=code: self.set_language(c))
            lgroup.addAction(act)
            lang_menu.addAction(act)

        menu.addSeparator()
        rmenu = menu.addMenu(_("Regole"))
        rmenu.addAction(_("Apri il file delle regole"), self.open_rules_file)
        rmenu.addAction(_("Ricarica"), lambda: self.rules.reload())
        manual = self.rules.manual_rules()
        if manual:
            rmenu.addSeparator()
            for name in manual:
                rmenu.addAction(f"▶ {name}", lambda n=name: self.rules.run_by_name(n))
        if self.rules.pending_commands():
            rmenu.addSeparator()
            rmenu.addAction(_("Approva i comandi…"), lambda: self._approve_commands(self.rules.pending_commands()))
        menu.addAction(_("Cosa ricordi?"), self.show_memory)
        menu.addAction(_("Cosa vedi?"), self.show_status)
        menu.addAction(_("Dimentica tutto"), self.forget)
        menu.addSeparator()
        menu.addAction(_("Esci"), QGuiApplication.instance().quit)
        menu.exec(e.globalPos())

    def set_language(self, code):
        """Cambia lingua subito: menu, fumetti, nomi di personaggi e accessori."""
        self.cfg["language"] = code
        self.cfg.save()
        set_language(code)
        if self._ask_box is not None:
            self._ask_box.close()
        self.say(_("Ok! Adesso parlo italiano."), 3, reply=True)

    def start_focus(self, minutes, quiet=False):
        self.attention.start_focus_session(minutes)
        if not quiet:
            self.say(_("Dormo nel mio angolo: ci vediamo tra {n} minuti. Buon lavoro!", n=minutes), 3, reply=True)
        QTimer.singleShot(1500, self._check_attention)

    def stop_focus(self):
        self.attention.stop_focus_session()
        self._check_attention()

    def set_skin(self, skin_id, quiet=False):
        if skin_id not in list_skins():
            raise ValueError(_("il personaggio «{skin}» non esiste (ci sono: {names})", skin=skin_id,
                               names=", ".join(list_skins())))
        self.cfg["skin"] = skin_id
        self._apply_skin()
        self.cfg.save()
        if not quiet:
            self.say(_("Come sto?"), 2, reply=True)

    def set_accessory(self, slot, aid, quiet=False):
        if slot not in accessories.SLOTS:
            raise ValueError(_("slot «{slot}» non valido (usa head, eyes o neck)", slot=slot))
        if aid not in (None, "none") and aid not in accessories.all_accessories():
            raise ValueError(_("l'accessorio «{aid}» non esiste", aid=aid))
        self.cfg.setdefault("accessories", {})[slot] = aid
        self.cfg.save()
        self._apply_skin()
        if not quiet:
            self.say(_("Come sto?"), 2, reply=True)

    # ---------- azioni per le regole ----------
    def rule_jump(self, times=1):
        if self.state in ("poof", "dragged"):
            return
        if self.state == "sleep":
            self.set_state("idle", 1)
        self._hops = max(1, min(times, 10))
        if not self.airborne:
            self._hop()

    def rule_party(self):
        for i in range(4):
            self.hearts.append([self.sprite_x + random.randint(0, int(50 * self.k)),
                                self.sprite_y - int((10 + i * 8) * self.k), 40 + i * 6])
        self.rule_jump(2)

    def _approve_commands(self, cmds):
        """Le regole vogliono eseguire dei comandi: li mostra e chiede il permesso."""
        if not self.rules.file_is_safe():
            QMessageBox.warning(self, _("Regole di Byte"),
                                _("Il file delle regole ({path}) può essere modificato da altri utenti, "
                                  "quindi non eseguirò i suoi comandi.\n\nSistemalo con:  chmod 600 {path}",
                                  path=self.rules.path))
            return
        listing = "\n".join(f"  • {c}" for c in cmds)
        box = QMessageBox(self)
        box.setWindowTitle(_("Regole di Byte: comandi da approvare"))
        box.setIcon(QMessageBox.Warning)
        box.setText(_("Le tue regole vogliono eseguire questi comandi sul computer:") + "\n\n" + listing + "\n\n" +
                    _("Approvali solo se li hai scritti tu e sai cosa fanno. Se cambi un comando, te lo richiederò."))
        ok = box.addButton(_("Approva"), QMessageBox.AcceptRole)
        box.addButton(_("Non ora"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() == ok:
            self.rules.approve(cmds)
            self.say(_("Comandi approvati!"), 2, reply=True)

    def open_rules_file(self):
        path = self.rules.ensure_file()
        self.rules.reload(quiet=True)
        self.rules._check_commands()
        self.rules._open(str(path))
        self.say(_("Scrivi le regole e salva: le imparo subito!"), 4, reply=True)

    def _set_option(self, key, on):
        self.cfg[key] = on
        self.cfg.save()
        if key == "seasonal_skins":
            self._apply_skin()

    def _toggle_llm(self, on):
        self.cfg["llm"]["enabled"] = on
        self.cfg.save()
        if on:
            self.say(_("Vediamo se Ollama c'è..."), 2, reply=True)
            self.llm.check()

    def _llm_status(self, msg):
        if msg == "ok":
            self.say(_("Ho un cervello nuovo!"), 3, reply=True)
        else:
            self.cfg["llm"]["enabled"] = False
            self.cfg.save()
            QMessageBox.information(self, _("IA locale"), msg + "\n\n" + _("Per ora uso le mie frasi solite."))

    def _toggle_autostart(self, on):
        set_autostart(on)
        if on:
            self.say(_("Ci vediamo domattina!"), 2, reply=True)

    def status_text(self):
        st = self.watcher.state if self.watcher else _NoWatcher.state
        if system.IS_LINUX:
            none = _("nessuna (installa l'estensione: byte-pet --install-gnome-helper)")
        else:
            none = _("nessuna") + (f" ({self.watcher.why})" if getattr(self.watcher, "why", "") else "")
        src = {"gnome-helper": _("estensione GNOME «Byte helper»"), "kwin": _("script KWin (KDE)"), "x11": "X11",
               "windows": _("API di Windows"), "macos": _("API di macOS (Quartz)"), "none": none}[st["source"]]
        mode = {"normal": _("libero"), "quiet": _("tranquillo"), "hidden": _("nascosto"),
                "nap": _("dorme in un angolo")}[self.attention.mode]
        yes, no, dunno = _("sì"), _("no"), _("non lo so")
        if st.get("idle") is None and not st.get("locked"):
            here = dunno
        elif self._away_since:
            here = _("no, da {n} min", n=int((time.time() - self._away_since) // 60))
        else:
            here = yes
        skin = localized_name(skin_info(self.worn_skin), self.worn_skin)
        accs = [localized_name(accessories.all_accessories().get(a, {}), a) for a in self.worn_accessories.values()]
        lines = [
            _("Modalità: {mode}", mode=mode) + (f" ({self.attention.reason})" if self.attention.reason else ""),
            _("Schermi: {n}", n=len(self.world.screens)),
            _("Come vedo le finestre: {src}", src=src),
            _("App in primo piano: {app}", app=self.attention.focused_app() or dunno),
            _("Sta suonando: {what}", what=", ".join(p.split()[0] for p in st.get("media_playing", [])) or _("niente")),
            _("Non disturbare: {v}", v=yes if st.get("dnd") else no),
            _("Lavoro continuo: {n} min", n=int(self.attention.work_minutes())),
            _("Ci sei: {v}", v=here),
            _("Skin: {name}", name=skin) + (" " + _("(di stagione)") if self.worn_skin != self.cfg["skin"] else ""),
            _("Accessori: {names}", names=", ".join(accs) or _("nessuno")),
            _("Timer e promemoria attivi: {n}", n=len(self.assistant.pending())),
        ]
        left = self.attention.focus_session_left()
        if left:
            lines.append(_("Concentrazione: mancano {n} min", n=int(left // 60)))
        lines.append(self.rules.summary())
        return "\n".join(lines)

    def show_status(self):
        QMessageBox.information(self, _("Cosa vede Byte"), self.status_text())

    def show_memory(self):
        QMessageBox.information(self, _("Il diario di Byte"), self.brain.summary())

    def forget(self):
        ok = QMessageBox.question(self, _("Dimentica tutto"),
                                  _("Byte dimenticherà tutto quello che ha imparato. Sicuro?"))
        if ok == QMessageBox.Yes:
            self.brain.forget()
            self.say(_("Chi sei? Piacere, Byte!"), 3, reply=True)

    def closeEvent(self, e):
        self.brain.save()
        super().closeEvent(e)
