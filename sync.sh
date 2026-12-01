#!/bin/sh
# Sincronizza la cartella del vault in notes/, controlla il build e fa commit + push.
#
# Uso:  ./sync.sh        (mostra il dry-run e chiede conferma)
#       ./sync.sh -y     (nessuna conferma)
#
# La cartella sorgente si può cambiare con la variabile VAULT_DIR.
set -eu

VAULT_DIR="${VAULT_DIR:-/Users/giovanni/Documents/Obsidian/Note/Matematti}"
REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
YES=0
[ "${1:-}" = "-y" ] && YES=1

[ -d "$VAULT_DIR" ] || { echo "Cartella del vault non trovata: $VAULT_DIR" >&2; exit 1; }
cd "$REPO_DIR"

# -rt senza -l: i link simbolici vengono saltati. File e cartelle nascosti esclusi.
RSYNC="rsync -rt --delete --exclude=.* $VAULT_DIR/ notes/"

echo "== Modifiche che verranno applicate a notes/ =="
CHANGES=$($RSYNC --dry-run --itemize-changes | grep -v '^\.' || true)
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

PY=python3
[ -x .venv/bin/python ] && PY=.venv/bin/python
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
