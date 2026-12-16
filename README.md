# QCM — capture d'écran → réponses dans le presse-papier

Un raccourci clavier prend une capture de l'écran et l'envoie à Claude. Claude repère
toutes les questions visibles et y répond. Chaque réponse est rangée dans un « slot »
(1 à 9), que d'autres raccourcis copient dans le presse-papier.

Testé sur **Ubuntu 24.04, GNOME 46, Wayland**, clavier AZERTY.

---

## Modes

Deux modes exclusifs, activés par des alias zsh (dans `~/.zshrc`) :

| Commande | Mode |
|---|---|
| `wxcv` | **Mode QCM** (`./install.sh`) : tous les raccourcis ci-dessous. Ferme le terminal du mode qsdf |
| `qsdf` | **Mode terminal** (`./install.sh --term`) : petit terminal en bas de l'écran (35 % × 15 %, sans bordure, toujours au-dessus) qui lance `claude --dangerously-skip-permissions`. **`Ctrl+Tab`** le masque / l'affiche (la session est conservée). Les raccourcis QCM sont retirés |
| `Ctrl+Alt+K` | Dans les deux modes : retire tous les raccourcis, ferme le bandeau **et le terminal**, vide presse-papier et réponses. **En mode qsdf**, efface aussi **toutes les conversations Claude Code des 12 dernières heures** (voir ci-dessous) |

**Effacement des conversations Claude (`Ctrl+Alt+K` en mode qsdf)** : `qcm.py purge-claude` supprime,
pour chaque session dont la transcription a été modifiée depuis `QCM_PURGE_HOURS` heures (12 par défaut),
quel que soit le dossier ou l'outil (terminal qsdf, VS Code, autre terminal) :
`~/.claude/projects/*/<id>.jsonl` et `<id>/`, `~/.claude/file-history/<id>`, `~/.claude/session-env/<id>`,
`~/.claude/plans/*-<id>.md`, ainsi que les lignes récentes de `~/.claude/history.jsonl` (flèche ↑).
La mémoire (`projects/*/memory`) et les réglages ne sont pas touchés. **Irréversible.**
Voir ce qui serait effacé sans rien toucher : `.venv/bin/python qcm.py purge-claude --dry-run`.
Une session encore ouverte ailleurs (ex. VS Code) peut recréer son fichier en continuant à écrire.

- En mode qsdf, `Ctrl+Tab` est capté par GNOME : il ne change plus d'onglet dans Chrome,
  VS Code, etc. (`Ctrl+Shift+Tab` et `Shift+Tab` restent libres, y compris dans Claude Code).
- Le terminal se ferme tout seul quand on quitte `claude` (`/exit`, `Ctrl+D`).
- Si le terminal ne reprend pas le focus quand il réapparaît (protection anti-vol de focus
  de GNOME), il suffit de cliquer dedans.

---

## Raccourcis

| Raccourci | Action |
|---|---|
| `Ctrl+Alt+Q` | Capture l'écran, analyse, enregistre les réponses ; **la réponse 1 est copiée** |
| `Ctrl+Alt` + **pavé 1…9** | Copie la réponse N |
| `Ctrl+Super` + **pavé 1…9** | Copie la réponse N **et** affiche un bandeau en bas de l'écran |
| `Tab` | Comme `Ctrl+Alt+Q` : capture + analyse ; met à jour le bandeau permanent |
| `Shift+Tab` | Affiche / masque le **bandeau permanent** de toutes les réponses (`1. B — Paris · 2. 42 …`) |
| `Ctrl+Alt+K` | Supprime tous les raccourcis QCM, vide le presse-papier et efface les réponses (sans aucun affichage) |

- **Tab et Shift+Tab sont capturés par GNOME** tant que QCM est installé : ils ne
  déplacent plus le focus, ni dans la page ni ailleurs (terminal, éditeur…). `Ctrl+Alt+K`
  les rend à toutes les applications.
- Le bandeau permanent est masqué juste avant chaque capture et revient ensuite : il ne
  figure jamais sur l'image. Pendant l'analyse, il affiche « analyse… ». S'il est masqué,
  l'analyse ne le fait pas réapparaître.
- *Super* = touche Windows.
- Le pavé numérique nécessite **NumLock allumé**.
- Les slots suivent **l'ordre d'affichage à l'écran** (haut → bas, gauche → droite), et
  non les numéros affichés. Des questions non numérotées, ou numérotées 12, 13, 14,
  vont dans les slots 1, 2, 3.
- Une analyse prend environ **5 à 8 s**. Rien ne s'affiche pendant ce temps, car les
  notifications sont désactivées.

En ligne de commande :

```bash
.venv/bin/python qcm.py capture          # capture + analyse
.venv/bin/python qcm.py show             # détail : réponses, explications, confiance
.venv/bin/python qcm.py copy 2           # copie la réponse 2
.venv/bin/python qcm.py copy 2 --overlay # idem + bandeau
.venv/bin/python qcm.py toggle           # affiche / masque le bandeau permanent
.venv/bin/python qcm.py term             # lance le terminal Claude Code (term-toggle / term-stop)
```

---

## Installation

```bash
sudo apt install gnome-screenshot xclip   # gnome-screenshot : méthode de capture de secours
cd ~/Documents/tools/devTools/qcm
./install.sh
```

`install.sh` :
- crée le venv `.venv` (avec accès à PyGObject du système) et installe le SDK `anthropic` ;
- crée `~/.config/qcm/config.env` s'il n'existe pas (un fichier existant n'est jamais écrasé) ;
- enregistre les raccourcis GNOME. On peut le relancer sans risque : il remplace ses
  propres entrées (`qcm-*`) sans toucher aux autres raccourcis personnalisés.

Désinstaller : `Ctrl+Alt+K` ou `./install.sh --uninstall`. Réinstaller : `./install.sh`.

**Prérequis** : Claude Code installé et connecté. Il est trouvé automatiquement, y compris
celui fourni par l'extension VS Code. Sinon, une clé API (voir `QCM_BACKEND`).

---

## Configuration — `~/.config/qcm/config.env`

Les raccourcis GNOME ne lisent pas `~/.zshrc` : toute la configuration passe par ce fichier.
Les changements s'appliquent dès l'action suivante, sans réinstaller.

| Variable | Valeurs | Rôle |
|---|---|---|
| `QCM_BACKEND` | `claude-code` *(défaut)* \| `api` | Passer par Claude Code (abonnement) ou par l'API (clé, facturée à part) |
| `QCM_CLAUDE_BIN` | chemin | Chemin de Claude Code s'il n'est pas trouvé automatiquement |
| `ANTHROPIC_API_KEY` | clé | Seulement pour `QCM_BACKEND=api` |
| `QCM_MODEL` | `claude-sonnet-5-5` *(défaut)* | Modèle utilisé |
| `QCM_EFFORT` | `low` \| `medium` \| `high` | Réflexion : compromis vitesse / justesse |
| `QCM_COPY` | `texte` \| `lettre` \| `complet` | Ce qui est copié : `Paris`, `B` ou `B) Paris` |
| `QCM_NOTIFY` | `0` \| `1` | Notifications GNOME (désactivées par défaut) |
| `QCM_OVERLAY_SECONDS` | ex. `0.7` | Durée d'affichage du bandeau |
| `QCM_CLIPBOARD` | `xclip` *(défaut)* \| `wl-copy` | Outil de copie (voir « Focus ») |
| `QCM_TIMEOUT` | secondes, défaut `180` | Délai maximal d'une analyse |
| `QCM_TERM_CWD` | chemin, vide par défaut | Dossier de départ imposé du terminal Claude Code (mode qsdf). Vide = le dossier où `qsdf` est tapé |
| `QCM_PURGE_HOURS` | heures, défaut `12` | Fenêtre effacée par `Ctrl+Alt+K` en mode qsdf |
| `QCM_TERM_FONT` | ex. `Monospace 10` | Police du terminal |
| `QCM_TERM_OPACITY` | `0`…`1`, défaut `0.85` | Opacité du fond du terminal |

Les touches des raccourcis se règlent en haut de `install.sh` (`CAPTURE_KEY`,
`UNINSTALL_KEY`, `KEY`, `COPY_KEY_PREFIX`, `SHOW_KEY_PREFIX`), puis on relance `./install.sh`.

---

## Extension Chrome — remplissage automatique

Le dossier [extension/](extension/) contient une extension qui lance l'analyse puis
**coche ou remplit les réponses directement dans la page**.

| Raccourci (Chrome) | Action |
|---|---|
| `Alt+Shift+Q` | Fait comme `Ctrl+Alt+Q` (capture + analyse), puis remplit la page |
| `Alt+Shift+F` | Remplit la page avec la dernière analyse, sans nouvelle capture |
| `Alt+Shift+A` | Ouvre le popup de l’extension (« Activer l’extension » dans `chrome://extensions/shortcuts`) |

L'icône de l'extension sert aussi : deux boutons, et le compte rendu de la dernière
exécution. Le badge affiche le nombre de réponses remplies : vert si tout est rempli,
orange s'il en manque, `!` en cas d'erreur.

**Installation**
1. `extension/install-host.sh` : déclare l'hôte natif auprès de Chrome et de Brave.
2. Dans `chrome://extensions`, activer le **mode développeur**, puis **Charger
   l'extension non empaquetée** et choisir le dossier `extension/`.
3. Pour changer les raccourcis : `chrome://extensions/shortcuts`.

**Fonctionnement**
```
raccourci ─▶ background.js ─▶ connectNative("com.qcm.host") ─▶ host/qcm_host.py
          ─▶ qcm.py capture (même chose que Ctrl+Alt+Q) ─▶ answers.json renvoyé à l'extension
          ─▶ fill.js injecté dans l'onglet : associe chaque réponse à une question, puis coche / remplit
```
- Une page ou une extension ne peut pas émettre une vraie touche système : un
  `KeyboardEvent` reste dans la page et GNOME ne le voit jamais. L'extension exécute
  donc directement la commande liée à `Ctrl+Alt+Q`. Chrome interdit aussi les
  raccourcis `Ctrl+Alt`, d'où `Alt+Shift`.
- Pour associer une réponse à une question, `fill.js` compare le texte de la réponse
  à celui des options (ou à la lettre, en dernier recours) et l'intitulé de la question
  au texte autour des champs. L'ordre d'affichage sert à départager.
- Champs gérés : boutons radio, cases à cocher (natifs ou ARIA `role=radio` et
  `role=checkbox`), champs texte, nombre, `textarea` et `select`. Les questions
  contenues dans des iframes ne sont pas gérées.
- La clé `key` du manifeste fixe l'ID de l'extension (`nncnkmfcaifajnoenehpiecgiegjjifm`),
  que l'hôte natif autorise dans `allowed_origins`.

---

## Fonctionnement

```
Ctrl+Alt+Q ─▶ capture (D-Bus GNOME Shell, sans flash) ─▶ ~/.cache/qcm/screen.png
           ─▶ Claude (Claude Code headless ou API) + schéma JSON imposé
           ─▶ ~/.cache/qcm/answers.json  (questions, lettres, réponse, explication, confiance)
           ─▶ réponse 1 copiée (xclip)

Ctrl+Alt+pavé N ─▶ lit answers.json ─▶ copie la réponse N   (+ overlay.py avec Ctrl+Super)
```

### Fichiers

| Fichier | Rôle |
|---|---|
| [qcm.py](qcm.py) | Programme principal : capture, appel à Claude, slots, presse-papier |
| [overlay.py](overlay.py) | Bandeau en bas de l'écran (fenêtre GTK 3 sans fond, sans focus) ; `--persistent` : bandeau permanent (Shift+Tab), relit `~/.cache/qcm/panel.json`, SIGUSR1/SIGUSR2 = masquer/ré-afficher pendant une capture |
| [term.py](term.py) | Terminal Claude Code en overlay (mode qsdf) : GTK 3 + VTE sous XWayland, SIGUSR1 = masquer/afficher, pid dans `~/.cache/qcm/term.pid` |
| [install.sh](install.sh) | Installation, configuration, raccourcis GNOME, mode `--term` (qsdf), désinstallation |
| [test/questions.html](test/questions.html) | Page de quiz de test (plusieurs questions par page, Précédent / Suivant) |
| [test/focus.html](test/focus.html) | Page qui journalise les pertes de focus et les touches reçues |
| `~/.cache/qcm/qcm.log` | Journal : captures, erreurs, erreurs du bandeau |

### Capture d'écran (Wayland)

Sous GNOME Wayland, `scrot` et `xdotool` ne fonctionnent pas, et l'API de capture de
GNOME Shell est réservée à quelques programmes autorisés. On tente, dans l'ordre :

1. **D-Bus `org.gnome.Shell.Screenshot` avec `flash=False`** : le script prend
   temporairement le nom de bus `org.gnome.Screenshot`, comme le fait `gnome-screenshot`.
   C'est la seule méthode sans écran blanc.
2. **`gnome-screenshot -f`** : fonctionne, mais impose un flash blanc.
3. **Portail `xdg-desktop-portal`** : affiche une demande d'autorisation (échoue souvent
   pour un script lancé hors Flatpak).

### Appel à Claude

- **Claude Code** (défaut) : `claude -p` en mode headless avec `--json-schema`, le
  modèle imposé (sans `--model`, Claude Code prenait Haiku), et un environnement
  isolé : seul l'outil `Read`, pas de MCP, pas de réglages ni de hooks utilisateur, pas
  d'historique. `--bare` n'est pas utilisable, car il ignore la connexion OAuth de
  l'abonnement.
- **API** : appel direct `messages.create` avec `output_config.format` (JSON Schema) et
  repli serveur automatique (`fallbacks: "default"`) si le modèle refuse.

---

## Points techniques découverts en route

- **Focus** : sous GNOME, `wl-copy` ouvre une fenêtre invisible pour accéder au
  presse-papier, ce qui fait perdre le focus à la fenêtre active pendant environ 16 ms.
  Ça a été mesuré avec `test/focus.html`. `xclip` passe par XWayland et n'en a pas
  besoin : c'est désormais l'outil par défaut. Le bandeau est une fenêtre `POPUP` qui
  ne prend pas non plus le focus.
- **Bandeau** : sous Wayland natif, une fenêtre ne peut pas choisir sa position.
  `overlay.py` tourne donc sous XWayland (`GDK_BACKEND=x11`) pour se placer en bas de
  l'écran.
- **Pavé numérique et Shift** : avec NumLock, `Shift` + pavé 1 envoie `KP_End` au lieu
  de `KP_1`. `Ctrl+Alt+Shift` + pavé a été testé : GNOME ne le distingue pas de
  `Ctrl+Alt` + pavé. D'où `Ctrl+Super` pour le bandeau.
- **AZERTY** : les chiffres de la rangée du haut demandent Shift, ce qui rend les
  combinaisons avec Shift ambiguës. Le pavé numérique évite le problème.
- **Ouverture des `.html`** : sur cette machine, les fichiers `.html` s'ouvrent par défaut
  avec `grok-bot`. Ouvrir les pages de test avec `google-chrome fichier.html`, ou changer
  le défaut : `xdg-mime default google-chrome.desktop text/html`.

---

## Limites connues

- L'outil ne voit que ce qui est **affiché** au moment de la capture : dézoomer ou faire
  plusieurs captures pour les longues pages.
- 9 slots au maximum par capture. Une nouvelle capture remplace les réponses précédentes.
- `Ctrl+Alt+K` ne vide pas l'**historique du presse-papier d'Albert** (module
  `clipboard` activé), qui garde les réponses copiées en mémoire.
- Les réponses peuvent être fausses. Le champ `confiance` (`qcm.py show`, ⚠ dans le
  bandeau) signale les cas douteux.

---

## Dépannage

| Symptôme | Piste |
|---|---|
| Un raccourci ne fait rien | `./install.sh` a-t-il été relancé après modification ? Vérifier avec `gsettings get org.gnome.settings-daemon.plugins.media-keys custom-keybindings` |
| Raccourci du pavé sans effet | NumLock allumé ? |
| Rien n'est copié après `Ctrl+Alt+Q` | `tail ~/.cache/qcm/qcm.log` (erreur de capture ou de Claude) |
| « Claude Code introuvable » | Définir `QCM_CLAUDE_BIN` dans la config |
| Flash blanc à la capture | La méthode D-Bus a échoué (raison dans `qcm.log`), repli sur `gnome-screenshot` |
| Le bandeau ne s'affiche pas | Tester `qcm.py copy 1 --overlay`, puis lire `qcm.log` |
