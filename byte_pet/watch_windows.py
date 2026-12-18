"""Windows: app in primo piano, finestre, inattivita' e schermo bloccato, con le API di sistema.

Solo ctypes: nessuna libreria da installare. Byte legge il nome del programma (es. "code", "chrome")
e la posizione delle finestre; mai i titoli.
Le coordinate sono pixel fisici, come quelli che usa Byte (Qt senza scala, DPI per monitor).
"""

import ctypes
import os
from ctypes import wintypes

from PySide6.QtCore import QRect

from .watchers import NativeWatcher

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
try:
    dwmapi = ctypes.WinDLL("dwmapi")
except OSError:
    dwmapi = None

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14
MONITOR_DEFAULTTONEAREST = 2
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
DESKTOP_SWITCHDESKTOP = 0x0100
SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow"}

EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def _sig(fn, restype, *argtypes):
    fn.restype = restype
    fn.argtypes = list(argtypes)


_sig(user32.EnumWindows, wintypes.BOOL, EnumWindowsProc, wintypes.LPARAM)
_sig(user32.IsWindowVisible, wintypes.BOOL, wintypes.HWND)
_sig(user32.IsIconic, wintypes.BOOL, wintypes.HWND)
_sig(user32.IsZoomed, wintypes.BOOL, wintypes.HWND)
_sig(user32.GetForegroundWindow, wintypes.HWND)
_sig(user32.GetWindowRect, wintypes.BOOL, wintypes.HWND, ctypes.POINTER(wintypes.RECT))
_sig(user32.GetWindowThreadProcessId, wintypes.DWORD, wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
_sig(user32.GetClassNameW, ctypes.c_int, wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
_sig(user32.MonitorFromWindow, wintypes.HANDLE, wintypes.HWND, wintypes.DWORD)
_sig(user32.GetMonitorInfoW, wintypes.BOOL, wintypes.HANDLE, ctypes.POINTER(MONITORINFO))
_sig(user32.GetLastInputInfo, wintypes.BOOL, ctypes.POINTER(LASTINPUTINFO))
_sig(user32.OpenInputDesktop, wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_sig(user32.CloseDesktop, wintypes.BOOL, wintypes.HANDLE)
_sig(kernel32.GetTickCount, wintypes.DWORD)
_sig(kernel32.OpenProcess, wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_sig(kernel32.CloseHandle, wintypes.BOOL, wintypes.HANDLE)
_sig(kernel32.QueryFullProcessImageNameW, wintypes.BOOL, wintypes.HANDLE, wintypes.DWORD,
     wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
try:
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    _get_long = user32.GetWindowLongPtrW
except AttributeError:  # Windows a 32 bit
    user32.GetWindowLongW.restype = ctypes.c_long
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _get_long = user32.GetWindowLongW
if dwmapi is not None:
    _sig(dwmapi.DwmGetWindowAttribute, ctypes.c_long, wintypes.HWND, wintypes.DWORD, ctypes.c_void_p,
         wintypes.DWORD)


def _rect(r):
    return QRect(r.left, r.top, r.right - r.left, r.bottom - r.top)


def window_rect(hwnd):
    """Il rettangolo visibile (senza i bordi invisibili che Windows 10/11 aggiunge alle finestre)."""
    r = wintypes.RECT()
    if dwmapi is not None and dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(r),
                                                           ctypes.sizeof(r)) == 0:
        return _rect(r)
    if user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return _rect(r)
    return None


def is_cloaked(hwnd):
    """Finestre "nascoste" da Windows (altri desktop virtuali, app di sistema sospese)."""
    if dwmapi is None:
        return False
    v = ctypes.c_int(0)
    ok = dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(v), ctypes.sizeof(v)) == 0
    return ok and v.value != 0


def class_name(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def monitor_rect(hwnd):
    mon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if mon and user32.GetMonitorInfoW(mon, ctypes.byref(info)):
        return _rect(info.rcMonitor)
    return None


def idle_seconds():
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return None
    return ((kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0


def screen_locked():
    """Con lo schermo bloccato il desktop di input e' quello sicuro di Windows: non si puo' aprire."""
    h = user32.OpenInputDesktop(0, False, DESKTOP_SWITCHDESKTOP)
    if not h:
        return True
    user32.CloseDesktop(h)
    return False


class WindowsWatcher(NativeWatcher):
    source = "windows"

    def __init__(self, screens_fn, parent=None):
        self._names = {}  # pid -> nome del programma
        super().__init__(screens_fn, parent)

    def process_name(self, pid):
        if pid in self._names:
            return self._names[pid]
        name = ""
        h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if h:
            try:
                buf = ctypes.create_unicode_buffer(1024)
                size = wintypes.DWORD(1024)
                if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                    name = os.path.basename(buf.value)
            finally:
                kernel32.CloseHandle(h)
        name = name.lower()
        if name.endswith(".exe"):
            name = name[:-4]
        if len(self._names) > 500:
            self._names.clear()
        self._names[pid] = name
        return name

    def snapshot(self):
        me = os.getpid()
        fg = user32.GetForegroundWindow()
        found = []  # dall'alto in basso

        def visit(hwnd, _lparam):
            try:
                if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd) or is_cloaked(hwnd):
                    return True
                if _get_long(hwnd, GWL_EXSTYLE) & (WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE):
                    return True
                if class_name(hwnd) in SHELL_CLASSES:
                    return True
                pid = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value == me:
                    return True
                rect = window_rect(hwnd)
                if rect is None or rect.width() < 50 or rect.height() < 50:
                    return True
                mon = monitor_rect(hwnd)
                found.append({
                    "rect": rect,
                    "app": self.process_name(pid.value),
                    "fullscreen": mon is not None and rect.contains(mon),
                    "maximized": bool(user32.IsZoomed(hwnd)),
                    "focus": bool(fg) and hwnd == fg,
                    "monitor": self.screen_for(rect),
                })
            except Exception:
                pass
            return True

        user32.EnumWindows(EnumWindowsProc(visit), 0)
        found.reverse()  # Byte le vuole dal basso verso l'alto
        focus = next((w for w in found if w["focus"]), None)
        return {"windows": found, "focus": focus, "idle": idle_seconds(), "locked": screen_locked(),
                "media_known": False, "dnd": False}
