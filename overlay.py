#!/usr/bin/env python3
"""Bandeau discret affiché en bas de l'écran (pas une notification GNOME).

    overlay.py "Titre" "Texte" [secondes]                -> bandeau temporaire (Ctrl+Super)
    overlay.py --persistent contenu.json fichier.pid    -> bandeau permanent (Shift+Tab)

Tourne sous XWayland (GDK_BACKEND=x11) : sous Wayland natif, une fenêtre ne peut
pas choisir sa position. Fenêtre POPUP = pas de vol de focus, toujours au-dessus.
Un clic ferme le bandeau.
"""
import json
import os
import signal
import sys
from pathlib import Path

os.environ["GDK_BACKEND"] = "x11"

import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

CSS = b"""
#bandeau { background: none; padding: 0 4px; }
/* pas de fond : une ombre noire garde le texte lisible sur fond clair comme sombre */
#titre, #texte { text-shadow: 0 0 3px #000, 1px 1px 2px #000; }
#titre { color: #c9d4ff; font-weight: bold; font-size: 10pt; }
#texte { color: #ffffff; font-weight: bold; font-size: 12pt; }
"""

BOTTOM_MARGIN = 2  # px au-dessus du bas de l'écran


def make_window() -> tuple[Gtk.Window, Gtk.Box]:
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    win = Gtk.Window(type=Gtk.WindowType.POPUP)
    win.set_app_paintable(True)
    screen = win.get_screen()
    if screen.get_rgba_visual() and screen.is_composited():  # fond transparent
        win.set_visual(screen.get_rgba_visual())

    def clear_bg(_w, cr):
        cr.set_source_rgba(0, 0, 0, 0)
        cr.set_operator(0)  # cairo.OPERATOR_CLEAR
        cr.paint()
        cr.set_operator(2)  # cairo.OPERATOR_OVER
        return False
    win.connect("draw", clear_bg)

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    box.set_name("bandeau")
    events = Gtk.EventBox()
    events.add(box)
    win.add(events)
    return win, box


def fill(win: Gtk.Window, box: Gtk.Box, title: str, text: str) -> None:
    """Remplace le contenu du bandeau, puis le recentre en bas de l'écran."""
    for child in box.get_children():
        box.remove(child)
    for name, value in (("titre", title), ("texte", text)):
        if value:
            lbl = Gtk.Label(label=value)
            lbl.set_name(name)
            lbl.set_line_wrap(True)
            lbl.set_max_width_chars(90)
            lbl.set_xalign(0.5)
            lbl.set_justify(Gtk.Justification.CENTER)
            box.pack_start(lbl, False, False, 0)
    box.show_all()
    # Taille naturelle imposée : sinon GTK peut garder une largeur minimale, le texte
    # se coupe alors en lignes très courtes qui débordent sous le bas de l'écran.
    _, nat = win.get_preferred_size()
    win.resize(nat.width, nat.height)
    display = Gdk.Display.get_default()
    monitor = display.get_primary_monitor() or display.get_monitor(0)
    geo = monitor.get_geometry()  # écran entier (pas la zone de travail) : collé tout en bas
    win.move(geo.x + (geo.width - nat.width) // 2,
             geo.y + geo.height - nat.height - BOTTOM_MARGIN)


def main_oneshot(argv: list[str]) -> int:
    title = argv[1] if len(argv) > 1 else ""
    text = argv[2] if len(argv) > 2 else ""
    seconds = float(argv[3]) if len(argv) > 3 else 1.5
    win, box = make_window()
    win.get_child().connect("button-press-event", lambda *_: Gtk.main_quit())
    fill(win, box, title, text)
    win.show_all()
    GLib.timeout_add(int(seconds * 1000), Gtk.main_quit)
    Gtk.main()
    return 0


def main_persistent(content: Path, pidfile: Path) -> int:
    """Bandeau permanent (Shift+Tab). Affiche `content` ({"title", "text"}) et se met à
    jour quand le fichier change. SIGUSR1 = masquer (avant une capture), SIGUSR2 = ré-afficher,
    SIGTERM = fermer."""
    win, box = make_window()

    def reload(*_):
        try:
            data = json.loads(content.read_text())
        except (OSError, ValueError):
            data = {"title": "QCM", "text": "Aucune réponse — Tab pour analyser"}
        fill(win, box, data.get("title", ""), data.get("text", ""))

    def hide():
        win.hide()
        Gdk.Display.get_default().flush()  # disparaît avant la capture
        return True

    def show():
        reload()
        win.show_all()
        return True

    monitor = Gio.File.new_for_path(str(content)).monitor_file(Gio.FileMonitorFlags.NONE, None)
    monitor.connect("changed", lambda _m, _f, _o, ev:
                    reload() if ev == Gio.FileMonitorEvent.CHANGES_DONE_HINT else None)
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGUSR1, hide)
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGUSR2, show)
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, lambda: Gtk.main_quit() or False)

    pidfile.write_text(str(os.getpid()))
    try:
        show()
        Gtk.main()
    finally:
        if pidfile.exists() and pidfile.read_text().strip() == str(os.getpid()):
            pidfile.unlink()
    return 0


def main() -> int:
    if len(sys.argv) >= 4 and sys.argv[1] == "--persistent":
        return main_persistent(Path(sys.argv[2]), Path(sys.argv[3]))
    return main_oneshot(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
