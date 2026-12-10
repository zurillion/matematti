#!/bin/sh
# Sincronizza la cartella del vault in notes/, controlla il build e fa commit + push.
#
# Uso:  ./sync.sh        (mostra il dry-run e chiede conferma)
#       ./sync.sh -y     (nessuna conferma)
#
# La cartella sorgente si può cambiare con la variabile VAULT_DIR.
set -eu

VAULT_DIR="${VAULT_DIR:-/Users/giovanni/Documents/Obsidian/Note/Matematica/Matematti}"
REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
YES=0
[ "${1:-}" = "-y" ] && YES=1

[ -d "$VAULT_DIR" ] || { echo "Cartella del vault non trovata: $VAULT_DIR" >&2; exit 1; }
cd "$REPO_DIR"

# Radice del vault (la cartella che contiene .obsidian): serve per trovare le immagini
# che Obsidian salva fuori dalla cartella sincronizzata.
VAULT_ROOT="$VAULT_DIR"
while [ "$VAULT_ROOT" != "/" ] && [ ! -d "$VAULT_ROOT/.obsidian" ]; do
  VAULT_ROOT="$(dirname "$VAULT_ROOT")"
done
[ -d "$VAULT_ROOT/.obsidian" ] || VAULT_ROOT="$VAULT_DIR"

PY=python3
[ -x .venv/bin/python ] && PY=.venv/bin/python

# -rt senza -l: i link simbolici vengono saltati. File e cartelle nascosti esclusi.
# Esclusi anche i file di backup (*.bak, *.bak2, *~). _allegati/ è gestita da allegati.py e non viene toccata da rsync.
RSYNC="rsync -rt --delete --exclude=.* --exclude=*.bak --exclude=*.bak[0-9]* --exclude=*~ --exclude=/_allegati/ $VAULT_DIR/ notes/"
ALLEGATI="$PY allegati.py --notes notes --vault $VAULT_ROOT"

echo "== Modifiche che verranno applicate a notes/ =="
CHANGES=$( { $RSYNC --dry-run --itemize-changes | grep -v '^\.' || true; $ALLEGATI --src "$VAULT_DIR" --dry-run; } )
if [ -z "$CHANGES" ]; then
  echo "(nessuna)"
else
  echo "$CHANGES"
fi

if [ $YES -eq 0 ]; then
  printf "Procedo? [s/N] "
  read -r ans
  case "$ans" in s|S|si|sì|y|Y) ;; *) echo "Annullato."; exit 0 ;; esac
fi

$RSYNC
$ALLEGATI >/dev/null
TMP_OUT="$(mktemp -d)"
trap 'rm -rf "$TMP_OUT"' EXIT
echo "== Build di controllo =="
"$PY" build.py --src notes --out "$TMP_OUT" --title Matematti

if [ -z "$(git status --porcelain -- notes)" ]; then
  echo "Nessuna modifica da pubblicare."
  exit 0
fi

git add -A -- notes
git commit -m "Aggiorna note $(date '+%Y-%m-%d %H:%M')"
git push
echo "Push fatto: la GitHub Action pubblicherà il sito tra un minuto circa."
