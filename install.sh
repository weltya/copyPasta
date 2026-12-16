#!/usr/bin/env bash
# Installe QCM : venv + SDK Anthropic, fichier de config, raccourcis GNOME.
#   ./install.sh              -> installe tout
#   ./install.sh --term       -> mode qsdf : terminal Claude Code en overlay (Ctrl+Tab)
#   ./install.sh --uninstall  -> retire les raccourcis
#   ./install.sh --uninstall --purge-claude -> idem + efface les conversations Claude Code récentes
# Les modes sont exclusifs : wxcv (QCM) ou qsdf (terminal). Ctrl+Alt+K retire tout.
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
VENV="$DIR/.venv"
RUN="$VENV/bin/python $DIR/qcm.py"
CONF="$HOME/.config/qcm/config.env"
SLOTS=9
CAPTURE_KEY='<Control><Alt>q'
UNINSTALL_KEY='<Control><Alt>k'           # supprime tous les raccourcis QCM (lui compris)
TAB_CAPTURE_KEY='Tab'                     # capture + analyse (Tab ne marche plus ailleurs !)
TAB_TOGGLE_KEY='<Shift>Tab'               # affiche / masque le bandeau permanent des réponses
TERM_TOGGLE_KEY='<Control>Tab'            # mode qsdf : masque / affiche le terminal Claude Code
KEY='KP_'                         # KP_ = pavé numérique (NumLock allumé) ; '' = rangée du haut
COPY_KEY_PREFIX='<Control><Alt>'          # + 1..9 : copie
SHOW_KEY_PREFIX='<Control><Super>'        # + 1..9 : copie + bandeau en bas de l'écran
# (Ctrl+Alt+Shift + pavé testé : GNOME ne le distingue pas de Ctrl+Alt + pavé.)
# Sur le pavé, Shift inverse NumLock : Shift + pavé 1 envoie KP_End, pas KP_1.
# On enregistre donc la touche « sans NumLock » quand le préfixe contient Shift.
KP_NAV=(_ KP_End KP_Down KP_Next KP_Left KP_Begin KP_Right KP_Home KP_Up KP_Prior)
key_for() {  # préfixe chiffre -> nom de touche à enregistrer
  if [[ "$KEY" == "KP_" && "$1" == *"<Shift>"* ]]; then echo "${KP_NAV[$2]}"; else echo "${KEY}$2"; fi
}

SCHEMA=org.gnome.settings-daemon.plugins.media-keys
BASE=/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings

current=$(gsettings get $SCHEMA custom-keybindings)
# Retire nos anciennes entrées (qcm-*) pour que le script soit ré-exécutable.
cleaned=$(python3 - "$current" <<'EOF'
import ast, sys
s = sys.argv[1].replace("@as ", "")
lst = [p for p in ast.literal_eval(s) if "/qcm-" not in p]
print(str(lst))
EOF
)

close_pid() {  # fichier.pid script
  local pid
  pid=$(cat "$1" 2>/dev/null || true)
  if [[ -n "$pid" ]] && grep -q "$2" "/proc/$pid/cmdline" 2>/dev/null; then kill "$pid"; fi
}
close_panel() { close_pid "$HOME/.cache/qcm/panel.pid" overlay.py; }
close_term() { close_pid "$HOME/.cache/qcm/term.pid" term.py; }

add() {  # id name binding command
  local path="$BASE/$1/"
  local s="$SCHEMA.custom-keybinding:$path"
  gsettings set "$s" name "$2"
  gsettings set "$s" binding "$3"
  gsettings set "$s" command "$4"
  paths+=("'$path'")
}
paths=()
apply_bindings() {  # remplace nos entrées qcm-* par celles ajoutées via add
  local joined new
  joined=$(IFS=,; echo "${paths[*]}")
  new=$(python3 -c "import ast,sys; l=ast.literal_eval(sys.argv[1]); print(str(l+[$joined]))" "$cleaned")
  gsettings set $SCHEMA custom-keybindings "$new"
}

if [[ "${1:-}" == "--term" ]]; then
  [[ -x "$VENV/bin/python" ]] || { echo "venv absent : lance d'abord ./install.sh (wxcv)."; exit 1; }
  close_panel
  # En mode qsdf, Ctrl+Alt+K efface aussi les conversations Claude Code récentes (QCM_PURGE_HOURS, 12 h)
  add qcm-uninstall "QCM supprimer les raccourcis + conversations Claude récentes" "$UNINSTALL_KEY" \
      "bash $DIR/install.sh --uninstall --purge-claude"
  add qcm-term-toggle "QCM masquer / afficher le terminal Claude" "$TERM_TOGGLE_KEY" "$RUN term-toggle"
  apply_bindings
  $RUN term
  cat <<EOF
Mode qsdf : terminal Claude Code en bas de l'écran.
  Ctrl+Tab     masque / affiche le terminal
  Ctrl+Alt+K   ferme le terminal, supprime les raccourcis et les conversations Claude des 12 dernières heures
  (wxcv pour revenir au mode QCM)
EOF
  exit 0
fi

if [[ "${1:-}" == "--uninstall" ]]; then
  gsettings set $SCHEMA custom-keybindings "$cleaned"
  # Efface aussi les entrées qcm-* elles-mêmes (nom, touche, commande) de dconf
  if command -v dconf >/dev/null; then
    for p in $(dconf list "$BASE/" 2>/dev/null | grep '^qcm-'); do dconf reset -f "$BASE/$p"; done
  fi
  echo "Raccourcis QCM retirés."
  # Vide le presse-papier (CLIPBOARD + sélection PRIMARY) via xclip : ne vole pas le focus
  if [[ -n "${DISPLAY:-}" ]] && command -v xclip >/dev/null; then
    printf '' | xclip -selection clipboard -t UTF8_STRING >/dev/null 2>&1 || true
    printf '' | xclip -selection primary -t UTF8_STRING >/dev/null 2>&1 || true
  fi
  # Ferme le bandeau permanent et le terminal Claude Code s'ils sont affichés
  close_panel
  close_term
  # Efface les réponses enregistrées (slots 1..9), la dernière capture et le bandeau
  rm -f "$HOME/.cache/qcm/answers.json" "$HOME/.cache/qcm/screen.png" \
        "$HOME/.cache/qcm/panel.json" "$HOME/.cache/qcm/panel.pid" "$HOME/.cache/qcm/term.pid"
  echo "Presse-papier vidé, réponses et capture effacées."
  if [[ "${2:-}" == "--purge-claude" ]]; then
    sleep 1  # laisse claude (terminal fermé ci-dessus) finir d'écrire avant d'effacer
    $RUN purge-claude
  fi
  # Aucun retour visuel volontairement (pas de bandeau ni de notification).
  exit 0
fi

echo "==> venv + SDK anthropic"
python3 -m venv --system-site-packages "$VENV"   # system-site-packages : accès à PyGObject (gi)
"$VENV/bin/pip" install -q --upgrade anthropic

echo "==> config ($CONF)"
mkdir -p "$(dirname "$CONF")"
if [[ ! -f "$CONF" ]]; then
  cat > "$CONF" <<'EOF'
# Moteur : claude-code (ton abonnement, via Claude Code) | api (clé API, un peu plus rapide)
QCM_BACKEND=claude-code
# Chemin de Claude Code si non trouvé automatiquement
#QCM_CLAUDE_BIN=/home/moi/.local/bin/claude
# Clé API Anthropic, seulement pour QCM_BACKEND=api (https://platform.claude.com/settings/keys)
ANTHROPIC_API_KEY=
# Modèle et effort (low | medium | high) : medium = bon compromis vitesse/justesse
QCM_MODEL=claude-sonnet-5-5
QCM_EFFORT=medium
# Ce qui est copié : texte (texte de la réponse) | lettre (ex. B) | complet (B) texte)
QCM_COPY=texte
# Notifications : 0 = aucune (erreurs seulement dans ~/.cache/qcm/qcm.log) | 1 = activées
QCM_NOTIFY=0
# Durée d'affichage du bandeau en bas de l'écran (Ctrl+Alt+Shift+N), en secondes
QCM_OVERLAY_SECONDS=1.5
# Outil de copie : xclip (ne vole pas le focus) | wl-copy (vole le focus ~16 ms sous GNOME)
QCM_CLIPBOARD=xclip
EOF
  chmod 600 "$CONF"
fi

close_term  # modes exclusifs : le mode QCM ferme le terminal du mode qsdf

echo "==> raccourcis GNOME"
add qcm-capture "QCM capture" "$CAPTURE_KEY" "$RUN capture"
add qcm-uninstall "QCM supprimer les raccourcis" "$UNINSTALL_KEY" "bash $DIR/install.sh --uninstall"
add qcm-tab "QCM capture (Tab)" "$TAB_CAPTURE_KEY" "$RUN capture"
add qcm-tab-toggle "QCM afficher / masquer le bandeau" "$TAB_TOGGLE_KEY" "$RUN toggle"
for i in $(seq 1 $SLOTS); do
  add "qcm-copy$i" "QCM copier réponse $i" "${COPY_KEY_PREFIX}$(key_for "$COPY_KEY_PREFIX" $i)" "$RUN copy $i"
  add "qcm-show$i" "QCM copier + afficher réponse $i" "${SHOW_KEY_PREFIX}$(key_for "$SHOW_KEY_PREFIX" $i)" "$RUN copy $i --overlay"
done
apply_bindings

cat <<EOF

OK.
  Ctrl+Alt+Q              capture l'écran et répond (la réponse 1 est copiée)
  Tab                     capture + analyse (Tab ne déplace plus le focus tant que QCM est installé)
  Shift+Tab               affiche / masque le bandeau permanent de toutes les réponses
  Ctrl+Alt+K              supprime les raccourcis QCM + vide le presse-papier et les réponses
  qsdf                    passe en mode terminal Claude Code (./install.sh --term)
  Ctrl+Alt+[${KEY:-}1..9]    copie la réponse n°1..9
  Ctrl+Super+[${KEY:-}1..9]  copie la réponse n°1..9 + bandeau en bas de l'écran
  (KP_ = pavé numérique, NumLock allumé)
  $RUN show               affiche les dernières réponses
EOF
command -v gnome-screenshot >/dev/null || echo "
Conseillé : sudo apt install gnome-screenshot   (capture silencieuse sous Wayland)"
