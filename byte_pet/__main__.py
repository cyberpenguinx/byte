"""Avvio di Byte.

  byte-pet                         avvia Byte (se c'e' gia', lo fa riapparire)
  byte-pet --status                cosa sta facendo e perche'
  byte-pet --show                  interrompe la sessione di concentrazione
  byte-pet --quit                  chiude Byte
  byte-pet --install-gnome-helper  installa l'estensione GNOME (app in primo piano e finestre)
"""

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from .i18n import _, set_language
from .system import IS_LINUX, IS_MAC, IS_WINDOWS, user_id

SOCKET_NAME = f"byte-pet-{user_id()}"
HELPER_UUID = "bytepet-helper@bytepet.github.io"


def install_gnome_helper():
    src = Path(__file__).parent / "gnome-extension" / HELPER_UUID
    if os.environ.get("FLATPAK_ID"):  # in Flatpak XDG_DATA_HOME e' dentro ~/.var/app
        base = Path.home() / ".local/share"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    dest = base / "gnome-shell" / "extensions" / HELPER_UUID
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest)
    print(_("Estensione copiata in {dest}", dest=dest))
    if shutil.which("gnome-extensions"):
        r = subprocess.run(["gnome-extensions", "enable", HELPER_UUID], capture_output=True, text=True)
        ok, err = r.returncode == 0, r.stderr.strip()
    else:  # es. dentro Flatpak: chiediamo a GNOME Shell via D-Bus
        r = subprocess.run(["gdbus", "call", "--session", "--dest", "org.gnome.Shell.Extensions",
                            "--object-path", "/org/gnome/Shell/Extensions",
                            "--method", "org.gnome.Shell.Extensions.EnableExtension", HELPER_UUID],
                           capture_output=True, text=True) if shutil.which("gdbus") else None
        ok, err = (r is not None and r.returncode == 0), (r.stderr.strip() if r else _("gdbus non trovato"))
    print(_("Estensione attivata.") if ok else _("Non sono riuscito ad attivarla subito: {err}", err=err))
    print(_("Su Wayland GNOME carica le estensioni nuove solo dopo aver fatto logout e login."))
    print(_("Dopo il login, se serve: gnome-extensions enable {uuid}", uuid=HELPER_UUID))


def send(command):
    """Manda un comando al Byte gia' avviato. Restituisce la risposta o None."""
    from PySide6.QtNetwork import QLocalSocket
    sock = QLocalSocket()
    sock.connectToServer(SOCKET_NAME)
    if not sock.waitForConnected(500):
        return None
    sock.write(command.encode() + b"\n")
    sock.waitForBytesWritten(500)
    sock.waitForReadyRead(1500)
    return bytes(sock.readAll()).decode().strip()


def serve(pet, app):
    from PySide6.QtNetwork import QLocalServer
    QLocalServer.removeServer(SOCKET_NAME)
    server = QLocalServer(app)
    server.listen(SOCKET_NAME)

    def on_connection():
        conn = server.nextPendingConnection()

        def on_ready():
            cmd = bytes(conn.readAll()).decode().strip()
            if cmd == "quit":
                conn.write(_("Ciao ciao!").encode() + b"\n")
                conn.flush()
                app.quit()
            else:
                if cmd == "show":
                    pet.stop_focus()
                conn.write(pet.status_text().encode() + b"\n")
            conn.flush()
            conn.disconnectFromServer()

        conn.readyRead.connect(on_ready)

    server.newConnection.connect(on_connection)
    return server


def hide_dock_icon():
    """macOS: Byte non compare nel Dock ne' nel selettore delle app (ha l'icona nella barra dei menu)."""
    try:
        from AppKit import NSApplication, NSApplicationActivationPolicyAccessory
        NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    except Exception:
        pass


def watch_late_scale(pet, app):
    """All'accesso Byte puo' partire prima che il desktop dica a X11 la scala dello schermo.

    Qt legge i DPI solo all'avvio: se nei primi due minuti la scala risulta diversa, Byte si riavvia
    (cosi' tornano giusti anche menu e caratteri), al massimo una volta per ogni valore.
    """
    from PySide6.QtCore import QTimer
    from .pet import scale_for_dpi
    from .system import x11_dpi

    timer = QTimer(app)
    started = time.monotonic()

    def check():
        if time.monotonic() - started > 120:
            timer.stop()
            return
        dpi = x11_dpi()
        if dpi is None or scale_for_dpi(dpi) == pet.px or os.environ.get("BYTE_RESTART_DPI") == str(dpi):
            return
        timer.stop()
        pet.brain.save()
        os.environ["BYTE_RESTART_DPI"] = str(dpi)
        args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.orig_argv[1:]
        os.execv(sys.executable, [sys.executable, *args])

    timer.timeout.connect(check)
    timer.start(2000)


def main():
    from .config import Config
    set_language(Config().get("language", "auto"))
    parser = argparse.ArgumentParser(prog="byte-pet", description=_("Byte, il pinguino che vive sul desktop."))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--status", action="store_true", help=_("mostra cosa sta facendo Byte e perché"))
    group.add_argument("--show", action="store_true", help=_("interrompe la sessione di concentrazione"))
    group.add_argument("--quit", action="store_true", help=_("chiude Byte"))
    group.add_argument("--autostart", choices=["on", "off"],
                       help=_("fa partire Byte da solo quando entri nel desktop (on) o no (off)"))
    group.add_argument("--install-gnome-helper", action="store_true",
                       help=_("installa l'estensione GNOME per vedere app e finestre"))
    args = parser.parse_args()

    if args.install_gnome_helper:
        if not IS_LINUX:
            print(_("L'estensione GNOME serve solo su Linux."))
            return
        install_gnome_helper()
        return
    if args.autostart:
        from .autostart import autostart_command, set_autostart
        f = set_autostart(args.autostart == "on")
        if args.autostart == "on":
            print(_("Avvio automatico attivo: {f}", f=f) + "\n" + _("All'accesso parte: {cmd}", cmd=autostart_command()))
        else:
            print(_("Avvio automatico disattivato."))
        return

    # Su Wayland le finestre non possono posizionarsi da sole: usiamo XWayland.
    # Coordinate native (senza scala di Qt): Byte si ridimensiona da solo sugli schermi HiDPI,
    # cosi' le posizioni sono coerenti anche con piu' monitor.
    # Su macOS invece Qt e il sistema usano gia' gli stessi "punti": non si tocca niente.
    if IS_LINUX and os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    if IS_LINUX or IS_WINDOWS:
        os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")
    if IS_LINUX and os.environ.get("WAYLAND_DISPLAY") and not os.environ.get("DISPLAY"):
        print(_("Byte ha bisogno di XWayland (manca DISPLAY): senza, su Wayland non può muoversi."), file=sys.stderr)

    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    app.setApplicationName("Byte")

    command = "status" if args.status else "show" if args.show else "quit" if args.quit else None
    reply = send(command or "show")
    if reply is not None:
        print(reply if command != "show" and command else _("Byte è già sveglio.") + "\n" + reply)
        return
    if command:
        print(_("Byte non è in esecuzione."))
        return

    from .pet import BytePet

    if IS_MAC:
        hide_dock_icon()

    app.setQuitOnLastWindowClosed(False)  # quando si nasconde non deve chiudersi
    signal.signal(signal.SIGINT, lambda *_: app.quit())  # Ctrl+C dal terminale

    pet = BytePet()
    pet.show_everywhere()
    server = serve(pet, app)  # noqa: F841 (deve restare vivo)
    if app.platformName() == "xcb":
        watch_late_scale(pet, app)
    app.aboutToQuit.connect(pet.brain.save)
    if pet.watcher:
        app.aboutToQuit.connect(pet.watcher.shutdown)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
