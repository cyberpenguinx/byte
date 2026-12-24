"""Le cose che cambiano da un sistema all'altro: suoni, notifiche, aprire file, batteria.

Linux, macOS e Windows. Niente dipendenze in piu': solo la libreria standard e Qt.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")

LINUX_ALARMS = ["/usr/share/sounds/freedesktop/stereo/alarm-clock-elapsed.oga",
                "/usr/share/sounds/freedesktop/stereo/complete.oga"]
MAC_ALARMS = ["/System/Library/Sounds/Glass.aiff", "/System/Library/Sounds/Ping.aiff"]
WIN_ALARMS = [r"C:\Windows\Media\Alarm01.wav", r"C:\Windows\Media\notify.wav"]

# su Windows le notifiche passano dall'icona nella barra delle applicazioni (la imposta pet.py)
tray_icon = None


def _quiet_popen(args):
    kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "stdin": subprocess.DEVNULL}
    if IS_WINDOWS:
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        subprocess.Popen(args, **kwargs)
    except OSError:
        pass


def play_sound(path):
    """Suona un file audio (su Windows solo .wav)."""
    path = Path(path)
    if not path.is_file():
        return
    if IS_WINDOWS:
        import winsound
        if path.suffix.lower() == ".wav":
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        else:
            winsound.MessageBeep()
        return
    if IS_MAC:
        _quiet_popen(["afplay", str(path)])
        return
    player = next((p for p in ("pw-play", "paplay", "canberra-gtk-play") if shutil.which(p)), None)
    if player:
        _quiet_popen([player, "-f", str(path)] if player == "canberra-gtk-play" else [player, str(path)])


def play_alarm_sound():
    sounds = WIN_ALARMS if IS_WINDOWS else MAC_ALARMS if IS_MAC else LINUX_ALARMS
    sound = next((s for s in sounds if Path(s).exists()), None)
    if sound:
        play_sound(sound)
    elif IS_WINDOWS:
        import winsound
        winsound.MessageBeep()


def _applescript_string(text):
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def desktop_notification(title, body):
    """Notifica di sistema (per esempio quando scade un timer e Byte e' nascosto)."""
    if IS_WINDOWS:
        if tray_icon is not None:
            from PySide6.QtWidgets import QSystemTrayIcon
            tray_icon.showMessage(str(title), str(body), QSystemTrayIcon.Information, 8000)
        return
    if IS_MAC:
        script = f"display notification {_applescript_string(body)} with title {_applescript_string(title)}"
        _quiet_popen(["osascript", "-e", script])
        return
    if shutil.which("gdbus"):
        _quiet_popen(["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications",
                      "--object-path", "/org/freedesktop/Notifications",
                      "--method", "org.freedesktop.Notifications.Notify",
                      "Byte", "uint32 0", "alarm-symbolic", str(title), str(body),
                      "@as []", "@a{sv} {}", "int32 -1"])


def open_target(target):
    """Apre un sito, un file o una cartella con il programma predefinito."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    target = str(target)
    if re.match(r"^(https?|mailto):", target):
        url = QUrl(target)
    else:
        url = QUrl.fromLocalFile(str(Path(os.path.expanduser(target))))
    QDesktopServices.openUrl(url)


# ---------- batteria ----------
def battery():
    """(percentuale, collegato alla corrente) oppure (None, None) se non c'e' una batteria."""
    try:
        if IS_WINDOWS:
            return _battery_windows()
        if IS_MAC:
            return _battery_mac()
        return _battery_linux()
    except (OSError, ValueError):
        return None, None


def _battery_linux():
    base = Path("/sys/class/power_supply")
    if not base.is_dir():
        return None, None
    on_ac = False
    for p in base.iterdir():
        try:
            if (p / "type").read_text(encoding="utf-8").strip() == "Mains" and (p / "online").read_text(encoding="utf-8").strip() == "1":
                on_ac = True
        except OSError:
            continue
    for p in sorted(base.iterdir()):
        try:
            if (p / "type").read_text(encoding="utf-8").strip() == "Battery" and (p / "capacity").exists():
                level = int((p / "capacity").read_text(encoding="utf-8").strip())
                status = (p / "status").read_text(encoding="utf-8").strip()
                return level, status in ("Charging", "Full") or on_ac
        except OSError:
            continue
    return None, None


def _battery_mac():
    out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=2).stdout
    m = re.search(r"(\d+)%", out)
    if not m:
        return None, None
    return int(m.group(1)), "AC Power" in out


def _battery_windows():
    import ctypes

    class SYSTEM_POWER_STATUS(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                    ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                    ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]

    st = SYSTEM_POWER_STATUS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
        return None, None
    if st.BatteryFlag & 128 or st.BatteryLifePercent == 255:  # nessuna batteria
        return None, None
    return int(st.BatteryLifePercent), st.ACLineStatus == 1


def shell_command(cmd):
    """Gli argomenti per eseguire un comando della shell di sistema."""
    if IS_WINDOWS:
        return {"args": cmd, "shell": True, "creationflags": subprocess.CREATE_NO_WINDOW}
    return {"args": ["/bin/sh", "-c", cmd], "start_new_session": True}


def x11_dpi():
    """I DPI che il desktop ha comunicato a X11 (Xft.dpi), oppure None se non ci sono (ancora)."""
    if not IS_LINUX or not shutil.which("xprop"):
        return None
    try:
        out = subprocess.run(["xprop", "-root", "RESOURCE_MANAGER"], capture_output=True, text=True, timeout=1).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"Xft\.dpi:(?:\\t|\s)*(\d+(?:\.\d+)?)", out)
    return float(m.group(1)) if m else None


def user_id():
    """Un identificativo dell'utente, per il nome del socket di Byte."""
    if hasattr(os, "getuid"):
        return str(os.getuid())
    import getpass
    return re.sub(r"\W", "_", getpass.getuser())
