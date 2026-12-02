#!/usr/bin/env python3
"""Copia in notes/_allegati/ le immagini incorporate nelle note ma salvate fuori dalla cartella.

Obsidian salva le immagini trascinate in una nota nella cartella degli allegati del vault
(per impostazione predefinita la radice del vault), quindi fuori dalla cartella sincronizzata.
Questo script cerca nelle note di --notes gli embed ![[file]] e ![](file) e copia SOLO
quei file, cercandoli nel vault per nome. Nient'altro del vault viene copiato.

Uso: python allegati.py --notes notes --vault /percorso/vault [--src cartella] [--dry-run]
--src (default: --notes) è la cartella di note da esaminare: con --dry-run si può passare
la cartella del vault per vedere cosa cambierebbe prima di sincronizzare.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
import unicodedata
from pathlib import Path
from urllib.parse import unquote

DEST = "_allegati"
ATTACH_EXT = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".avif", ".bmp", ".pdf"}
EMBED_RE = re.compile(r"!\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]|!\[[^\]]*\]\(<?([^)>]+?)>?\)")


def norm(name: str) -> str:
    return unicodedata.normalize("NFC", name).lower()


def wanted(notes: Path) -> set[str]:
    names = set()
    for md in notes.rglob("*.md"):
        if any(p.startswith(".") for p in md.relative_to(notes).parts):
            continue
        for m in EMBED_RE.finditer(md.read_text(encoding="utf-8")):
            target = (m.group(1) or unquote(m.group(2) or "")).strip()
            if "://" in target:
                continue
            name = Path(target).name
            if Path(name).suffix.lower() in ATTACH_EXT:
                names.add(norm(name))
    return names


def index(root: Path, skip: Path | None = None) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for f in root.rglob("*"):
        rel = f.relative_to(root)
        if any(p.startswith(".") for p in rel.parts) or f.is_symlink() or not f.is_file():
            continue
        if skip and skip in f.parents:
            continue
        found.setdefault(norm(f.name), f)
    return found


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--notes", default="notes")
    ap.add_argument("--vault", required=True)
    ap.add_argument("--src")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    notes, vault = Path(a.notes).resolve(), Path(a.vault).resolve()
    src_dir = Path(a.src).resolve() if a.src else notes
    dest = notes / DEST

    need = wanted(src_dir)
    inside = index(src_dir, skip=dest)          # già presenti nella cartella sincronizzata
    need -= inside.keys()
    in_vault = index(vault)

    copy = {n: in_vault[n] for n in sorted(need) if n in in_vault}
    missing = sorted(need - copy.keys())
    current = {norm(f.name): f for f in dest.glob("*")} if dest.is_dir() else {}

    for n, src in copy.items():
        old = current.get(n)
        if old is None or old.read_bytes() != src.read_bytes():
            print(f"  + allegato: {src.relative_to(vault)}")
            if not a.dry_run:
                dest.mkdir(exist_ok=True)
                if old is not None:
                    old.unlink()
                shutil.copy2(src, dest / src.name)
    for n, old in current.items():
        if n not in copy:
            print(f"  - allegato non più usato: {old.name}")
            if not a.dry_run:
                old.unlink()
    if dest.is_dir() and not any(dest.iterdir()) and not a.dry_run:
        dest.rmdir()
    for n in missing:
        print(f"  ! allegato non trovato nel vault: {n}", file=sys.stderr)


if __name__ == "__main__":
    main()
