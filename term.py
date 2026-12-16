#!/usr/bin/env python3
"""Terminal Claude Code en overlay, en bas de l'écran (mode qsdf).

    term.py fichier.pid

Fenêtre sans bordure, toujours au-dessus, semi-transparente, 35 % × 15 % de l'écran,
centrée en bas. Lance `claude --dangerously-skip-permissions`.
SIGUSR1 = masquer / ré-afficher (Ctrl+Tab), SIGTERM = fermer. Se ferme quand claude quitte.

Tourne sous XWayland (GDK_BACKEND=x11) : sous Wayland natif, une fenêtre ne peut pas
choisir sa position.
"""
import os
import signal
import sys
from pathlib import Path

os.environ["GDK_BACKEND"] = "x11"

import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gdk, GdkX11, GLib, Gtk, Pango, Vte  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from qcm import cfg, find_claude_bin, load_config  # noqa: E402

WIDTH_RATIO = 0.35
HEIGHT_RATIO = 0.15
BOTTOM_MARGIN = 2  # px au-dessus du bas de l'écran


def rgba(spec: str) -> Gdk.RGBA:
    c = Gdk.RGBA()
    c.parse(spec)
    return c


def main(pidfile: Path) -> int:
    load_config()

    win = Gtk.Window(title="Claude Code")
    win.set_decorated(False)
    win.set_keep_above(True)
    win.set_skip_taskbar_hint(True)
    win.set_skip_pager_hint(True)
    win.set_type_hint(Gdk.WindowTypeHint.UTILITY)
    win.set_app_paintable(True)
    screen = win.get_screen()
    if screen.get_rgba_visual() and screen.is_composited():  # fond semi-transparent
        win.set_visual(screen.get_rgba_visual())

    term = Vte.Terminal()
    term.set_font(Pango.FontDescription.from_string(cfg("QCM_TERM_FONT", "Monospace 10")))
    term.set_colors(rgba("#e6e6e6"), rgba(f"rgba(15,15,20,{cfg('QCM_TERM_OPACITY', '0.85')})"), None)
    term.set_scrollback_lines(5000)
    win.add(term)

    display = Gdk.Display.get_default()
    monitor = display.get_primary_monitor() or display.get_monitor(0)
    geo = monitor.get_geometry()
    w, h = int(geo.width * WIDTH_RATIO), int(geo.height * HEIGHT_RATIO)
    x, y = geo.x + (geo.width - w) // 2, geo.y + geo.height - h - BOTTOM_MARGIN
    win.set_default_size(w, h)

    def place_and_focus():
        win.move(x, y)
        win.show_all()
        win.move(x, y)  # certains gestionnaires ignorent le move avant l'affichage
        gdkwin = win.get_window()
        ts = GdkX11.x11_get_server_time(gdkwin) if isinstance(gdkwin, GdkX11.X11Window) else 0
        win.present_with_time(ts)
        term.grab_focus()

    def toggle():
        if win.get_visible():
            win.hide()
        else:
            place_and_focus()
        return True

    # Dossier où qsdf a été tapé (hérité via install.sh -> qcm.py term), sauf si la config l'impose
    cwd = os.path.expanduser(os.environ.get("QCM_TERM_CWD") or os.getcwd())
    argv = [find_claude_bin(), "--dangerously-skip-permissions"]
    term.spawn_async(Vte.PtyFlags.DEFAULT, cwd, argv,
                     ["TERM=xterm-256color", "COLORTERM=truecolor"],
                     GLib.SpawnFlags.DEFAULT, None, None, -1, None, None, None)
    term.connect("child-exited", lambda *_: Gtk.main_quit())
    win.connect("delete-event", lambda *_: Gtk.main_quit())

    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGUSR1, toggle)
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, lambda: Gtk.main_quit() or False)

    pidfile.write_text(str(os.getpid()))
    try:
        place_and_focus()
        Gtk.main()
    finally:
        if pidfile.exists() and pidfile.read_text().strip() == str(os.getpid()):
            pidfile.unlink()
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
