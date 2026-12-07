#!/usr/bin/env bash
# Déclare l'hôte natif « com.qcm.host » auprès de Chrome / Chromium / Brave.
#   ./install-host.sh              -> installe
#   ./install-host.sh --uninstall  -> retire
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
NAME=com.qcm.host
HOST="$DIR/host/qcm_host.py"
BROWSERS=(
  "$HOME/.config/google-chrome"
  "$HOME/.config/chromium"
  "$HOME/.config/BraveSoftware/Brave-Browser"
)

# ID de l'extension = dérivé de la clé publique « key » de manifest.json
# (sha256, 32 premiers caractères hexa, 0-f -> a-p). Il est donc fixe.
EXT_ID=$(python3 - "$DIR/manifest.json" <<'EOF'
import base64, hashlib, json, sys
key = json.load(open(sys.argv[1]))["key"]
h = hashlib.sha256(base64.b64decode(key)).hexdigest()[:32]
print(h.translate(str.maketrans("0123456789abcdef", "abcdefghijklmnop")))
EOF
)

for b in "${BROWSERS[@]}"; do
  [[ -d "$b" ]] || continue
  target="$b/NativeMessagingHosts/$NAME.json"
  if [[ "${1:-}" == "--uninstall" ]]; then
    rm -f "$target" && echo "retiré : $target"
    continue
  fi
  mkdir -p "$(dirname "$target")"
  cat > "$target" <<EOF
{
  "name": "$NAME",
  "description": "Pont entre l'extension QCM et qcm.py",
  "path": "$HOST",
  "type": "stdio",
  "allowed_origins": ["chrome-extension://$EXT_ID/"]
}
EOF
  echo "installé : $target"
done

if [[ "${1:-}" != "--uninstall" ]]; then
  chmod +x "$HOST"
  echo "ID de l'extension : $EXT_ID"
fi
