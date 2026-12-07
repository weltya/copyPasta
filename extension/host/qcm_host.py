#!/usr/bin/env python3
"""Hôte de messagerie native Chrome : fait le lien entre l'extension et qcm.py.

Chrome lance ce script à chaque demande et lui parle sur stdin/stdout :
chaque message = 4 octets (longueur, little-endian) + JSON UTF-8.

    {"action": "capture"}  -> lance `qcm.py capture` (ce que fait Ctrl+Alt+Q), renvoie les réponses
    {"action": "answers"}  -> renvoie les réponses de la dernière analyse

Réponse : {"ok": true, "questions": [...]} ou {"ok": false, "error": "..."}.
Rien d'autre ne doit être écrit sur stdout : Chrome couperait la connexion.
"""
import json
import struct
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]           # .../qcm
PYTHON = ROOT / ".venv" / "bin" / "python"
QCM = ROOT / "qcm.py"
STATE = Path.home() / ".cache" / "qcm" / "answers.json"
LOG = Path.home() / ".cache" / "qcm" / "qcm.log"


def read_message():
    raw = sys.stdin.buffer.read(4)
    if len(raw) < 4:
        return None
    (length,) = struct.unpack("<I", raw)
    return json.loads(sys.stdin.buffer.read(length))


def send_message(obj) -> None:
    data = json.dumps(obj, ensure_ascii=False).encode()
    sys.stdout.buffer.write(struct.pack("<I", len(data)) + data)
    sys.stdout.buffer.flush()


def load_state() -> dict:
    if not STATE.exists():
        raise RuntimeError("Aucune analyse enregistrée (lance d'abord une capture).")
    return json.loads(STATE.read_text())


def last_log_line() -> str:
    try:
        return LOG.read_text().strip().splitlines()[-1]
    except (OSError, IndexError):
        return ""


def capture() -> list:
    time.sleep(0.4)  # laisse le popup de l'extension se fermer avant la capture
    start = time.time()
    r = subprocess.run([str(PYTHON), str(QCM), "capture"], cwd=ROOT, timeout=300,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if r.returncode != 0:
        raise RuntimeError(f"qcm.py capture a échoué : {last_log_line() or 'analyse déjà en cours ?'}")
    state = load_state()
    if state.get("time", 0) < start:
        raise RuntimeError("answers.json n'a pas été mis à jour.")
    return state["questions"]


def main() -> int:
    msg = read_message()
    if msg is None:
        return 0
    try:
        action = msg.get("action")
        if action == "capture":
            questions = capture()
        elif action == "answers":
            questions = load_state()["questions"]
        else:
            raise RuntimeError(f"Action inconnue : {action!r}")
        send_message({"ok": True, "questions": questions})
    except Exception as e:  # noqa: BLE001 — toute erreur doit revenir à l'extension
        send_message({"ok": False, "error": str(e)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
