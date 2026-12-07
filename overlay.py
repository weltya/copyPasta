#!/usr/bin/env python3
"""Bandeau discret affiché en bas de l'écran (pas une notification GNOME).

    overlay.py "Titre" "Texte" [secondes]

Tourne sous XWayland (GDK_BACKEND=x11) : sous Wayland natif, une fenêtre ne peut
pas choisir sa position. Fenêtre POPUP = pas de vol de focus, toujours au-dessus.
Un clic ferme le bandeau.
"""
import os
import sys

os.environ["GDK_BACKEND"] = "x11"

import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

CSS = b"""
#bandeau { background: none; padding: 0 4px; }
/* pas de fond : une ombre noire garde le texte lisible sur fond clair comme sombre */
#titre, #texte { text-shadow: 0 0 3px #000, 1px 1px 2px #000; }
#titre { color: #c9d4ff; font-weight: bold; font-size: 10pt; }
#texte { color: #ffffff; font-weight: bold; font-size: 12pt; }
"""

BOTTOM_MARGIN = 2  # px au-dessus du bas de l'écran


def main() -> int:
    title = sys.argv[1] if len(sys.argv) > 1 else ""
    text = sys.argv[2] if len(sys.argv) > 2 else ""
    seconds = float(sys.argv[3]) if len(sys.argv) > 3 else 1.5

    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    win = Gtk.Window(type=Gtk.WindowType.POPUP)
    win.set_app_paintable(True)
    screen = win.get_screen()
    if screen.get_rgba_visual() and screen.is_composited():  # coins arrondis transparents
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
    for name, value in (("titre", title), ("texte", text)):
        if value:
            lbl = Gtk.Label(label=value)
            lbl.set_name(name)
            lbl.set_line_wrap(True)
            lbl.set_max_width_chars(70)
            lbl.set_xalign(0.5)
            lbl.set_justify(Gtk.Justification.CENTER)
            box.pack_start(lbl, False, False, 0)

    events = Gtk.EventBox()
    events.add(box)
    events.connect("button-press-event", lambda *_: Gtk.main_quit())
    win.add(events)
    win.show_all()

    # Centre horizontal, en bas de l'écran principal
    display = Gdk.Display.get_default()
    monitor = display.get_primary_monitor() or display.get_monitor(0)
    geo = monitor.get_geometry()  # écran entier (pas la zone de travail) : collé tout en bas
    _, nat = win.get_preferred_size()
    win.move(geo.x + (geo.width - nat.width) // 2,
             geo.y + geo.height - nat.height - BOTTOM_MARGIN)

    GLib.timeout_add(int(seconds * 1000), Gtk.main_quit)
    Gtk.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
