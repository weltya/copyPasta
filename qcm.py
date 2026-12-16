#!/usr/bin/env python3
"""QCM : capture l'écran, fait répondre Claude aux questions visibles,
et range chaque réponse dans un « slot » de presse-papier.

    qcm.py capture   -> capture + analyse ; copie la réponse 1 et notifie
    qcm.py copy N    -> copie la réponse N dans le presse-papier
    qcm.py copy N --overlay -> idem + bandeau en bas de l'écran
    qcm.py show      -> affiche les dernières réponses dans le terminal
    qcm.py toggle    -> affiche / masque le bandeau permanent des réponses (Shift+Tab)
    qcm.py term      -> lance le terminal Claude Code en overlay (mode qsdf)
    qcm.py term-toggle -> masque / affiche le terminal (Ctrl+Tab en mode qsdf)
    qcm.py term-stop -> ferme le terminal
    qcm.py purge-claude [heures] [--dry-run] -> efface les conversations Claude Code récentes (12 h)
"""
from __future__ import annotations

import base64
import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

CONFIG_FILE = Path.home() / ".config" / "qcm" / "config.env"
CACHE_DIR = Path.home() / ".cache" / "qcm"
STATE_FILE = CACHE_DIR / "answers.json"
SHOT_FILE = CACHE_DIR / "screen.png"
LOCK_FILE = CACHE_DIR / "capture.lock"
LOG_FILE = CACHE_DIR / "qcm.log"
PANEL_FILE = CACHE_DIR / "panel.json"  # contenu du bandeau permanent
PANEL_PID = CACHE_DIR / "panel.pid"    # présent = bandeau permanent affiché
TERM_PID = CACHE_DIR / "term.pid"      # présent = terminal Claude Code (mode qsdf) lancé

MAX_IMAGE_BYTES = 4_500_000  # limite API : 5 Mo par image (base64 compris ~)


# --------------------------------------------------------------------------- config
def load_config() -> None:
    """Les raccourcis GNOME ne chargent pas ~/.zshrc : on lit un fichier dédié."""
    if CONFIG_FILE.exists():
        for line in CONFIG_FILE.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def cfg(name: str, default: str) -> str:
    return os.environ.get(name, default) or default


def log(msg: str) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")


def notify(title: str, body: str = "", urgency: str = "normal") -> None:
    if cfg("QCM_NOTIFY", "0") != "1":
        return
    if shutil.which("notify-send"):
        subprocess.run(
            ["notify-send", "-a", "QCM", "-u", urgency,
             "-h", "string:x-canonical-private-synchronous:qcm", title, body],
            check=False,
        )


# --------------------------------------------------------------------------- screenshot
def screenshot_shell(path: Path) -> bool:
    """Capture via GNOME Shell en D-Bus, avec flash=False (pas d'écran blanc).

    GNOME n'autorise cette API qu'aux processus qui possèdent le nom de bus
    « org.gnome.Screenshot » : on le prend le temps de la capture, exactement
    comme le fait gnome-screenshot (qui, lui, force le flash)."""
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib

    name = "org.gnome.Screenshot"
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    owned = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                          "RequestName", GLib.Variant("(su)", (name, 4)),  # 4 = DO_NOT_QUEUE
                          GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, -1, None).unpack()[0]
    if owned != 1:  # 1 = PRIMARY_OWNER ; sinon gnome-screenshot tourne déjà
        return False
    try:
        ok, _ = bus.call_sync("org.gnome.Shell", "/org/gnome/Shell/Screenshot",
                              "org.gnome.Shell.Screenshot", "Screenshot",
                              GLib.Variant("(bbs)", (False, False, str(path))),  # curseur, flash, fichier
                              GLib.VariantType("(bs)"), Gio.DBusCallFlags.NONE, 10_000, None).unpack()
        return ok and path.exists() and path.stat().st_size > 0
    except GLib.Error as e:
        log(f"capture D-Bus GNOME Shell impossible : {e.message}")
        return False
    finally:
        bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                      "ReleaseName", GLib.Variant("(s)", (name,)), None,
                      Gio.DBusCallFlags.NONE, -1, None)


def screenshot_gnome(path: Path) -> bool:
    if not shutil.which("gnome-screenshot"):
        return False
    r = subprocess.run(["gnome-screenshot", "-f", str(path)], capture_output=True, timeout=15)
    return r.returncode == 0 and path.exists() and path.stat().st_size > 0


def screenshot_portal(path: Path) -> bool:
    """Secours : portail xdg-desktop-portal (peut afficher une demande d'autorisation)."""
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib

    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    loop = GLib.MainLoop()
    result: dict = {}
    token = f"qcm{os.getpid()}"
    sender = bus.get_unique_name()[1:].replace(".", "_")
    req_path = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"

    def on_response(_c, _s, _p, _i, _sig, params):
        result["code"], result["data"] = params.unpack()
        loop.quit()

    bus.signal_subscribe("org.freedesktop.portal.Desktop", "org.freedesktop.portal.Request",
                         "Response", req_path, None, Gio.DBusSignalFlags.NONE, on_response)
    bus.call_sync("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
                  "org.freedesktop.portal.Screenshot", "Screenshot",
                  GLib.Variant("(sa{sv})", ("", {"handle_token": GLib.Variant("s", token),
                                                 "interactive": GLib.Variant("b", False)})),
                  None, Gio.DBusCallFlags.NONE, -1, None)
    GLib.timeout_add_seconds(30, loop.quit)
    loop.run()
    if result.get("code") != 0:
        return False
    uri = result["data"].get("uri", "")
    src = Path(GLib.filename_from_uri(uri)[0])
    shutil.move(str(src), path)
    return True


def take_screenshot() -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    SHOT_FILE.unlink(missing_ok=True)
    if screenshot_shell(SHOT_FILE) or screenshot_gnome(SHOT_FILE) or screenshot_portal(SHOT_FILE):
        return SHOT_FILE
    raise RuntimeError("Capture d'écran impossible (installe gnome-screenshot).")


def image_payload(path: Path) -> tuple[str, str]:
    """Renvoie (media_type, base64). Réencode en JPEG si le PNG est trop gros."""
    data = path.read_bytes()
    media = "image/png"
    if len(data) > MAX_IMAGE_BYTES:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        pix = GdkPixbuf.Pixbuf.new_from_file(str(path))
        scale = min(1.0, 2560 / max(pix.get_width(), pix.get_height()))
        if scale < 1.0:
            pix = pix.scale_simple(int(pix.get_width() * scale), int(pix.get_height() * scale),
                                   GdkPixbuf.InterpType.HYPER)
        ok, data = pix.save_to_bufferv("jpeg", ["quality"], ["90"])
        media = "image/jpeg"
    return media, base64.standard_b64encode(data).decode()


# --------------------------------------------------------------------------- Claude
SYSTEM_PROMPT = """Tu reçois une capture d'écran. Repère TOUTES les questions visibles \
(QCM, vrai/faux, questions ouvertes courtes, calculs...), dans l'ordre de lecture \
(haut -> bas, gauche -> droite), et réponds à chacune. Les questions ne sont pas \
forcément numérotées à l'écran (ou leur numérotation ne commence pas à 1) : c'est la \
position dans ta liste qui compte, dans l'ordre où elles apparaissent.

Pour chaque question :
- "question" : l'intitulé, résumé en une ligne.
- "lettres" : les identifiants des options correctes tels qu'affichés (ex. ["B"], ["A","C"]); \
liste vide si ce n'est pas un QCM.
- "reponse" : le texte exact de la ou des bonnes options, tel qu'il apparaît à l'écran \
(plusieurs options séparées par " ; "). Pour une question ouverte, une réponse courte et directe.
- "explication" : une phrase maximum.
- "confiance" : "haute", "moyenne" ou "faible".

Ignore ce qui n'est pas une question (menus, publicités, barres d'outils). \
Si aucune question n'est visible, renvoie une liste vide."""

SCHEMA = {
    "type": "object",
    "properties": {
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "question": {"type": "string"},
                    "lettres": {"type": "array", "items": {"type": "string"}},
                    "reponse": {"type": "string"},
                    "explication": {"type": "string"},
                    "confiance": {"type": "string", "enum": ["haute", "moyenne", "faible"]},
                },
                "required": ["question", "lettres", "reponse", "explication", "confiance"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["questions"],
    "additionalProperties": False,
}


def ask_claude(image: Path) -> list[dict]:
    backend = cfg("QCM_BACKEND", "claude-code")
    if backend == "api":
        return ask_api(image)
    if backend == "claude-code":
        return ask_claude_code(image)
    raise RuntimeError(f"QCM_BACKEND inconnu : {backend!r} (claude-code | api)")


def find_claude_bin() -> str:
    """Claude Code : config > PATH > install autonome > binaire de l'extension VS Code."""
    explicit = os.environ.get("QCM_CLAUDE_BIN")
    if explicit:
        return explicit
    found = shutil.which("claude")
    if found:
        return found
    for p in (Path.home() / ".local/bin/claude", Path.home() / ".claude/local/claude"):
        if p.exists():
            return str(p)

    def version_key(p: Path) -> tuple:
        ver = p.parts[-4].removeprefix("anthropic.claude-code-").split("-")[0]
        return tuple(int(x) for x in ver.split(".") if x.isdigit())

    candidates = []
    for ext_dir in (".vscode/extensions", ".vscode-server/extensions", ".cursor/extensions"):
        candidates += (Path.home() / ext_dir).glob(
            "anthropic.claude-code-*/resources/native-binary/claude")
    if candidates:
        return str(max(candidates, key=version_key))
    raise RuntimeError("Claude Code introuvable (définis QCM_CLAUDE_BIN dans la config).")


def ask_claude_code(image: Path) -> list[dict]:
    """Passe par Claude Code en mode headless : utilise ton abonnement, pas de clé API."""
    cmd = [
        find_claude_bin(), "-p",
        f"Lis l'image {image} avec l'outil Read, puis réponds aux questions qu'elle contient.",
        "--model", cfg("QCM_MODEL", "claude-sonnet-5-5"),
        "--effort", cfg("QCM_EFFORT", "medium"),
        "--output-format", "json",
        "--json-schema", json.dumps(SCHEMA),
        "--system-prompt", SYSTEM_PROMPT,
        "--tools", "Read", "--allowedTools", "Read",
        # isolation : pas de MCP, pas de hooks/plugins utilisateur, pas d'historique
        "--strict-mcp-config", "--setting-sources", "project", "--no-session-persistence",
    ]
    env = {k: v for k, v in os.environ.items()
           if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "ANTHROPIC_API_KEY")}
    r = subprocess.run(cmd, cwd=image.parent, env=env, capture_output=True, text=True,
                       timeout=int(cfg("QCM_TIMEOUT", "180")))
    try:
        out = json.loads(r.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"Claude Code (code {r.returncode}) : {(r.stderr or r.stdout)[-300:]}")
    if out.get("is_error") or not out.get("structured_output"):
        raise RuntimeError(f"Claude Code : {str(out.get('result') or out.get('subtype'))[:300]}")
    return out["structured_output"]["questions"]


def ask_api(image: Path) -> list[dict]:
    import anthropic

    media, b64 = image_payload(image)
    client = anthropic.Anthropic()
    response = client.beta.messages.create(
        model=cfg("QCM_MODEL", "claude-sonnet-5-5"),
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # si le modèle refuse, l'API relance sur un modèle de secours
        output_config={
            "effort": cfg("QCM_EFFORT", "medium"),
            "format": {"type": "json_schema", "schema": SCHEMA},
        },
        system=SYSTEM_PROMPT,
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": media, "data": b64}},
                {"type": "text", "text": "Réponds aux questions de cette capture."},
            ],
        }],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Claude a refusé de répondre.")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("Réponse tronquée (max_tokens).")
    text = next(b.text for b in response.content if b.type == "text")
    return json.loads(text)["questions"]


# --------------------------------------------------------------------------- presse-papier
def clip_text(q: dict) -> str:
    mode = cfg("QCM_COPY", "texte")
    letters = ", ".join(q.get("lettres") or [])
    if mode == "lettre" and letters:
        return letters
    if mode == "complet" and letters:
        return f"{letters}) {q['reponse']}"
    return q["reponse"]


def set_clipboard(text: str) -> None:
    """xclip par défaut : sous GNOME Wayland, wl-copy ouvre une fenêtre invisible pour
    prendre le focus (GNOME n'a pas de protocole « data-control »), ce qui fait perdre
    le focus à la fenêtre active ~16 ms. xclip passe par XWayland : aucun focus requis,
    et GNOME synchronise le presse-papier X11 avec celui de Wayland."""
    tool = cfg("QCM_CLIPBOARD", "xclip")
    if tool == "xclip" and os.environ.get("DISPLAY") and shutil.which("xclip"):
        subprocess.run(["xclip", "-selection", "clipboard", "-t", "UTF8_STRING"],
                       input=text.encode(), check=True, timeout=5,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif shutil.which("wl-copy"):
        subprocess.run(["wl-copy", "--", text], check=True, timeout=5)
    else:
        raise RuntimeError("Ni xclip ni wl-copy n'est installé.")


def load_answers() -> list[dict]:
    if not STATE_FILE.exists():
        return []
    return json.loads(STATE_FILE.read_text()).get("questions", [])


def summary(questions: list[dict]) -> str:
    lines = []
    for i, q in enumerate(questions, 1):
        letters = ",".join(q.get("lettres") or [])
        tag = f"{letters} — " if letters else ""
        flag = " ⚠" if q.get("confiance") == "faible" else ""
        lines.append(f"{i}. {q['question'][:45]}\n    → {tag}{q['reponse'][:70]}{flag}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- bandeau permanent
def _pid_from(pidfile: Path, script: str) -> int | None:
    """PID lu dans `pidfile` si ce processus exécute bien `script`, sinon None."""
    try:
        pid = int(pidfile.read_text().strip())
        if script in Path(f"/proc/{pid}/cmdline").read_text():
            return pid
    except (OSError, ValueError):
        pass
    return None


def panel_pid() -> int | None:
    """PID du bandeau permanent s'il tourne, sinon None."""
    return _pid_from(PANEL_PID, "overlay.py")


def panel_set(title: str, text: str) -> None:
    """Met à jour le contenu du bandeau permanent (il relit le fichier tout seul)."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    PANEL_FILE.write_text(json.dumps({"title": title, "text": text}, ensure_ascii=False))


def panel_signal(sig: int) -> None:
    pid = panel_pid()
    if pid:
        os.kill(pid, sig)


def panel_answers(questions: list[dict], seconds: float) -> None:
    parts = []
    for i, q in enumerate(questions, 1):
        letters = ",".join(q.get("lettres") or [])
        flag = " ⚠" if q.get("confiance") == "faible" else ""
        parts.append(f"{i}. {letters + ' — ' if letters else ''}{q['reponse'][:80]}{flag}")
    panel_set(f"QCM · {len(questions)} réponse(s) · {seconds:.0f}s · n°1 copiée",
              "   ·   ".join(parts))


def cmd_toggle() -> int:
    """Shift+Tab : ferme le bandeau permanent s'il est affiché, sinon l'ouvre."""
    pid = panel_pid()
    if pid:
        os.kill(pid, signal.SIGTERM)
        return 0
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a") as errlog:
        subprocess.Popen(
            [sys.executable, str(Path(__file__).with_name("overlay.py")),
             "--persistent", str(PANEL_FILE), str(PANEL_PID)],
            start_new_session=True, stdout=subprocess.DEVNULL, stderr=errlog)
    return 0


# --------------------------------------------------------------------------- terminal (qsdf)
def term_start() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    # Lancé depuis un terminal Claude Code, ces variables feraient croire à claude qu'il est imbriqué
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
    with LOG_FILE.open("a") as errlog:
        subprocess.Popen([sys.executable, str(Path(__file__).with_name("term.py")), str(TERM_PID)],
                         start_new_session=True, env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=errlog)


def cmd_term() -> int:
    """qsdf : lance le terminal s'il ne tourne pas déjà."""
    if not _pid_from(TERM_PID, "term.py"):
        term_start()
    return 0


def cmd_term_toggle() -> int:
    pid = _pid_from(TERM_PID, "term.py")
    if pid:
        os.kill(pid, signal.SIGUSR1)
    else:
        term_start()
    return 0


def cmd_term_stop() -> int:
    pid = _pid_from(TERM_PID, "term.py")
    if pid:
        os.kill(pid, signal.SIGTERM)
    return 0


def cmd_purge_claude(hours: float, dry_run: bool = False) -> int:
    """Efface les conversations Claude Code modifiées depuis `hours` heures (Ctrl+Alt+K en
    mode qsdf) : transcriptions, fichiers liés à ces sessions, et lignes récentes de
    l'historique des messages tapés (flèche ↑). La mémoire et les réglages ne sont pas touchés."""
    root = Path.home() / ".claude"
    cutoff = time.time() - hours * 3600
    targets: list[Path] = []

    ids = set()
    for transcript in root.glob("projects/*/*.jsonl"):
        if transcript.stat().st_mtime >= cutoff:
            ids.add(transcript.stem)
            targets.append(transcript)
            targets.append(transcript.with_suffix(""))  # dossier <id>/ (sous-agents, résultats)
    for sid in ids:
        targets += [root / "file-history" / sid, root / "session-env" / sid]
        targets += root.glob(f"plans/*-{sid}.md")

    removed = 0
    for t in targets:
        if not t.exists():
            continue
        removed += 1
        if dry_run:
            print(t)
        elif t.is_dir():
            shutil.rmtree(t)
        else:
            t.unlink()

    history = root / "history.jsonl"
    kept, dropped = [], 0
    if history.exists():
        for line in history.read_text().splitlines(keepends=True):
            try:
                recent = json.loads(line).get("timestamp", 0) / 1000 >= cutoff
            except (ValueError, AttributeError):
                recent = False
            if recent:
                dropped += 1
            else:
                kept.append(line)
        if dropped and not dry_run:
            tmp = history.with_suffix(".tmp")
            tmp.write_text("".join(kept))
            os.chmod(tmp, 0o600)
            tmp.replace(history)

    msg = (f"{len(ids)} conversation(s), {removed} fichier(s)/dossier(s), "
           f"{dropped} ligne(s) d'historique de moins de {hours:g} h")
    print(("[simulation] " if dry_run else "effacé : ") + msg)
    if not dry_run:
        log(f"purge Claude : {msg}")
    return 0


# --------------------------------------------------------------------------- commandes
def cmd_capture() -> int:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    lock = LOCK_FILE.open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        notify("QCM", "Analyse déjà en cours…")
        return 1

    t0 = time.time()
    try:
        if panel_pid():  # le bandeau ne doit pas figurer sur la capture
            panel_signal(signal.SIGUSR1)
            time.sleep(0.2)
        try:
            shot = take_screenshot()
        finally:
            panel_set("QCM", "analyse…")
            panel_signal(signal.SIGUSR2)
        notify("QCM", "Capture prise, analyse en cours…")
        questions = ask_claude(shot)
    except Exception as e:  # noqa: BLE001 — on veut toujours notifier l'utilisateur
        log(f"ERREUR capture: {e!r}")
        panel_set("QCM — erreur", str(e)[:200])
        notify("QCM — erreur", str(e), urgency="critical")
        return 1

    STATE_FILE.write_text(json.dumps({"time": time.time(), "questions": questions},
                                     ensure_ascii=False, indent=2))
    log(f"capture OK: {len(questions)} question(s) en {time.time() - t0:.1f}s")
    if not questions:
        panel_set("QCM", "Aucune question détectée.")
        notify("QCM", "Aucune question détectée.")
        return 0
    panel_answers(questions, time.time() - t0)
    set_clipboard(clip_text(questions[0]))
    notify(f"QCM — {len(questions)} réponse(s) ({time.time() - t0:.0f}s) · n°1 copiée",
           summary(questions))
    return 0


def show_overlay(title: str, text: str) -> None:
    """Lance le bandeau en bas de l'écran, détaché : le raccourci rend la main tout de suite."""
    with LOG_FILE.open("a") as errlog:  # erreurs éventuelles du bandeau -> qcm.log
        subprocess.Popen(
            [sys.executable, str(Path(__file__).with_name("overlay.py")),
             title, text, cfg("QCM_OVERLAY_SECONDS", "1.5")],
            start_new_session=True, stdout=subprocess.DEVNULL, stderr=errlog)


def cmd_copy(n: int, overlay: bool = False) -> int:
    questions = load_answers()
    if not 1 <= n <= len(questions):
        notify("QCM", f"Pas de réponse n°{n} ({len(questions)} disponible(s)).")
        if overlay:
            show_overlay(f"Pas de réponse n°{n}", f"{len(questions)} réponse(s) disponible(s)")
        return 1
    q = questions[n - 1]
    set_clipboard(clip_text(q))
    notify(f"QCM — réponse {n} copiée", f"{q['question'][:90]}\n→ {clip_text(q)[:120]}")
    if overlay:
        letters = ", ".join(q.get("lettres") or [])
        flag = "  ⚠ peu sûr" if q.get("confiance") == "faible" else ""
        show_overlay(f"Réponse {n} copiée · {q['question'][:80]}",
                     f"{letters + ' — ' if letters else ''}{q['reponse'][:160]}{flag}")
    return 0


def cmd_show() -> int:
    questions = load_answers()
    if not questions:
        print("Aucune réponse enregistrée.")
        return 0
    for i, q in enumerate(questions, 1):
        letters = ",".join(q.get("lettres") or []) or "-"
        print(f"[{i}] {q['question']}\n    {letters} : {q['reponse']}"
              f"  ({q['confiance']})\n    {q['explication']}\n")
    return 0


def main(argv: list[str]) -> int:
    load_config()
    if len(argv) >= 2 and argv[1] == "capture":
        return cmd_capture()
    if len(argv) >= 3 and argv[1] == "copy" and argv[2].isdigit():
        return cmd_copy(int(argv[2]), overlay="--overlay" in argv[3:])
    if len(argv) >= 2 and argv[1] == "show":
        return cmd_show()
    if len(argv) >= 2 and argv[1] == "toggle":
        return cmd_toggle()
    if len(argv) >= 2 and argv[1] == "term":
        return cmd_term()
    if len(argv) >= 2 and argv[1] == "term-toggle":
        return cmd_term_toggle()
    if len(argv) >= 2 and argv[1] == "term-stop":
        return cmd_term_stop()
    if len(argv) >= 2 and argv[1] == "purge-claude":
        args = [a for a in argv[2:] if a != "--dry-run"]
        hours = float(args[0]) if args else float(cfg("QCM_PURGE_HOURS", "12"))
        return cmd_purge_claude(hours, dry_run="--dry-run" in argv[2:])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
