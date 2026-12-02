#!/usr/bin/env python3
"""Genera un sito statico da una cartella di note Obsidian.

Uso:
    python build.py [--src notes] [--out _site] [--title "Le mie note"]

Legge SOLO i file dentro --src (i link simbolici vengono ignorati).
Supporta: wikilink [[Nota]], [[Nota|alias]], [[Nota#Titolo]], embed di immagini
![[img.png|300]], callout > [!note], ==evidenziato==, commenti %% %%,
frontmatter (title, publish: false per escludere una nota), tabelle,
note a piè di pagina, liste di attività.
"""
from __future__ import annotations

import argparse
import html
import os
import re
import shutil
import unicodedata
from pathlib import Path

from markdown_it import MarkdownIt
from mdit_py_plugins.anchors import anchors_plugin
from mdit_py_plugins.footnote import footnote_plugin
from mdit_py_plugins.front_matter import front_matter_plugin
from mdit_py_plugins.tasklists import tasklists_plugin

HERE = Path(__file__).resolve().parent
HOME_NAMES = ("index", "home", "readme")
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".avif", ".bmp"}


# ---------------------------------------------------------------- utilità

def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^\w\s-]", "", text.lower())
    return re.sub(r"[\s_-]+", "-", text).strip("-") or "pagina"


def nfc(text: str) -> str:
    """I nomi file su macOS possono essere in forma NFD: confronta sempre in NFC."""
    return unicodedata.normalize("NFC", text)


def natural_key(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def split_frontmatter(text: str) -> tuple[dict, str]:
    meta: dict[str, str] = {}
    m = re.match(r"^---\s*\n(.*?)\n---\s*(\n|$)", text, re.S)
    if not m:
        return meta, text
    for line in m.group(1).splitlines():
        kv = re.match(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$", line)
        if kv:
            meta[kv.group(1).lower()] = kv.group(2).strip().strip("'\"")
    return meta, text[m.end():]


# ---------------------------------------------------------------- raccolta

class Note:
    def __init__(self, src: Path, rel: Path, meta: dict, body: str):
        self.src, self.rel, self.meta, self.body = src, rel, meta, body
        self.title = meta.get("title") or rel.stem
        parts = [slugify(p) for p in rel.parent.parts] + [slugify(rel.stem)]
        self.url = "/".join(parts) + ".html"


def collect(src: Path):
    notes: list[Note] = []
    files: dict[str, Path] = {}  # allegati: nome file minuscolo -> percorso relativo
    for root, dirs, names in os.walk(src, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and not (Path(root) / d).is_symlink())
        for name in names:
            p = Path(root) / name
            if name.startswith(".") or p.is_symlink():
                continue
            rel = p.relative_to(src)
            if p.suffix.lower() == ".md":
                meta, body = split_frontmatter(p.read_text(encoding="utf-8"))
                if meta.get("publish", "").lower() in ("false", "no"):
                    print(f"  escluso (publish: false): {rel}")
                    continue
                notes.append(Note(p, rel, meta, body))
            else:
                files.setdefault(nfc(name).lower(), rel)
                files.setdefault(nfc(rel.as_posix()).lower(), rel)
    # la nota "home" diventa index.html
    for n in notes:
        if n.rel.parent == Path(".") and n.rel.stem.lower() in HOME_NAMES:
            n.url = "index.html"
            break
    return notes, files


# ---------------------------------------------------------------- conversione Obsidian -> Markdown

CODE_SPLIT = re.compile(r"(```[\s\S]*?```|~~~[\s\S]*?~~~|`[^`\n]*`)")
WIKI = re.compile(r"(!?)\[\[([^\]\|#]*)(#[^\]\|]*)?(?:\|([^\]]*))?\]\]")


class Converter:
    def __init__(self, notes: list[Note], files: dict[str, Path]):
        self.by_name: dict[str, Note] = {}
        for n in notes:
            self.by_name.setdefault(n.rel.stem.lower(), n)
            self.by_name[n.rel.with_suffix("").as_posix().lower()] = n
        self.files = files
        self.used_files: set[Path] = set()
        self.missing: list[tuple[str, str]] = []

    def rel_url(self, target: str, current: Note) -> str:
        base = os.path.dirname(current.url)
        return os.path.relpath(target, base or ".").replace(os.sep, "/")

    def wikilink(self, m: re.Match, cur: Note) -> str:
        bang, target, anchor, alias = m.group(1), m.group(2).strip(), m.group(3), m.group(4)
        key = target.lower().removesuffix(".md")
        # allegati (immagini, pdf, ...)
        if bang or Path(target).suffix and Path(target).suffix.lower() != ".md":
            t = nfc(target).lower()
            f = self.files.get(t) or self.files.get(Path(t).name)
            if f:
                self.used_files.add(f)
                url = self.rel_url("files/" + f.as_posix(), cur)
                if f.suffix.lower() in IMAGE_EXT:
                    width = f' width="{alias}"' if alias and alias.isdigit() else ""
                    alt = html.escape(alias if alias and not alias.isdigit() else f.stem)
                    return f'<img src="{html.escape(url)}" alt="{alt}"{width} loading="lazy">'
                return f'<a href="{html.escape(url)}">{html.escape(alias or f.name)}</a>'
        note = self.by_name.get(key) if key else cur
        heading = (anchor or "").lstrip("#")
        label = alias or (f"{target} › {heading}" if target and heading else target or heading)
        if note is None:
            # nota non pubblicata: solo testo, nessun contenuto esposto
            self.missing.append((cur.rel.as_posix(), target))
            return f'<span class="missing" title="Nota non pubblicata">{html.escape(label)}</span>'
        frag = "#" + slugify(anchor.lstrip("#").split("^")[0]) if anchor else ""
        url = (self.rel_url(note.url, cur) if note is not cur else "") + frag
        cls = ' class="embed-link"' if bang else ""
        return f'<a href="{html.escape(url)}"{cls}>{html.escape(label)}</a>'

    def preprocess(self, note: Note) -> str:
        out = []
        for i, chunk in enumerate(CODE_SPLIT.split(note.body)):
            if i % 2:  # blocco di codice: invariato
                out.append(chunk)
                continue
            chunk = re.sub(r"%%[\s\S]*?%%", "", chunk)
            chunk = WIKI.sub(lambda m: self.wikilink(m, note), chunk)
            chunk = re.sub(r"==([^=\n]+)==", r"<mark>\1</mark>", chunk)
            chunk = re.sub(r"\s\^[\w-]+$", "", chunk, flags=re.M)  # block id
            out.append(chunk)
        return "".join(out)


CALLOUT = re.compile(r"<blockquote>\s*<p>\[!(\w+)\]([+-]?)[ \t]*([^\n<]*)(\n|</p>)")


def callouts(body: str) -> str:
    def rep(m):
        kind, title, end = m.group(1).lower(), m.group(3).strip(), m.group(4)
        title = title or kind.capitalize()
        head = f'<blockquote class="callout callout-{kind}"><p class="callout-title">{title}</p>'
        return head + ("<p>" if end == "\n" else "")
    return CALLOUT.sub(rep, body).replace("<p></p>", "")


def make_md() -> MarkdownIt:
    md = MarkdownIt("commonmark", {"html": True, "typographer": True, "breaks": True})
    md.enable(["table", "strikethrough"])
    md.use(front_matter_plugin).use(footnote_plugin).use(tasklists_plugin)
    md.use(anchors_plugin, min_level=1, max_level=6, slug_func=slugify)
    return md


# ---------------------------------------------------------------- pagina

def build_tree(notes: list[Note]) -> dict:
    tree: dict = {}
    for n in notes:
        node = tree
        for part in n.rel.parent.parts:
            node = node.setdefault(part, {})
        node.setdefault("__notes__", []).append(n)
    return tree


def render_nav(tree: dict, cur: Note) -> str:
    cur_dirs = cur.rel.parent.parts

    def walk(node: dict, path: tuple = ()) -> str:
        items = []
        home = [n for n in node.get("__notes__", []) if n.url == "index.html"]
        for n in home:  # la home sempre in cima
            active = ' aria-current="page"' if n is cur else ""
            href = os.path.relpath(n.url, os.path.dirname(cur.url) or ".").replace(os.sep, "/")
            items.append(f'<li><a href="{html.escape(href)}"{active}>{html.escape(n.title)}</a></li>')
        for name in sorted((k for k in node if k != "__notes__"), key=natural_key):
            p = path + (name,)
            is_open = cur_dirs[: len(p)] == p
            items.append(
                f'<li><details{" open" if is_open else ""}><summary>{html.escape(name)}</summary>'
                f"{walk(node[name], p)}</details></li>"
            )
        for n in sorted((n for n in node.get("__notes__", []) if n not in home), key=lambda n: natural_key(n.title)):
            href = os.path.relpath(n.url, os.path.dirname(cur.url) or ".").replace(os.sep, "/")
            active = ' aria-current="page"' if n is cur else ""
            items.append(f'<li><a href="{html.escape(href)}"{active}>{html.escape(n.title)}</a></li>')
        return "<ul>" + "".join(items) + "</ul>"
    return walk(tree)


def page(template: str, site_title: str, note: Note, nav: str, content: str) -> str:
    depth = note.url.count("/")
    root = "../" * depth or "./"
    has_h1 = content.lstrip().startswith("<h1")
    heading = "" if has_h1 else f"<h1>{html.escape(note.title)}</h1>"
    return (template
            .replace("{{site_title}}", html.escape(site_title))
            .replace("{{title}}", html.escape(note.title))
            .replace("{{root}}", root)
            .replace("{{nav}}", nav)
            .replace("{{content}}", heading + content))


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default="notes")
    ap.add_argument("--out", default="_site")
    ap.add_argument("--title", default=os.environ.get("SITE_TITLE", "Note"))
    a = ap.parse_args()

    src, out = Path(a.src).resolve(), Path(a.out).resolve()
    if not src.is_dir():
        raise SystemExit(f"Cartella sorgente non trovata: {src}")
    if out == src or src in out.parents:
        raise SystemExit("La cartella di output non può stare dentro quella delle note.")

    notes, files = collect(src)
    if not notes:
        raise SystemExit("Nessuna nota trovata.")
    conv, md = Converter(notes, files), make_md()
    template = (HERE / "template.html").read_text(encoding="utf-8")
    tree = build_tree(notes)

    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    shutil.copy(HERE / "style.css", out / "style.css")
    shutil.copytree(HERE / "assets", out / "assets")

    for n in notes:
        body = callouts(md.render(conv.preprocess(n)))
        target = out / n.url
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page(template, a.title, n, render_nav(tree, n), body), encoding="utf-8")

    # copia solo gli allegati effettivamente usati dalle note pubblicate
    for f in conv.used_files:
        dest = out / "files" / f
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src / f, dest)

    if not (out / "index.html").exists():  # nessuna nota home: indice generato
        home = Note(src, Path("index.md"), {"title": a.title}, "")
        home.url = "index.html"
        links = "".join(
            f'<li><a href="{html.escape(n.url)}">{html.escape(n.title)}</a></li>'
            for n in sorted(notes, key=lambda n: natural_key(n.rel.as_posix()))
        )
        (out / "index.html").write_text(
            page(template, a.title, home, render_nav(tree, home), f"<ul>{links}</ul>"), encoding="utf-8")

    (out / ".nojekyll").touch()
    print(f"Generate {len(notes)} pagine e {len(conv.used_files)} allegati in {out}")
    for page_rel in sorted(n.url for n in notes):
        print("  " + page_rel)
    if conv.missing:
        print("Link a note non pubblicate (resi come testo):")
        for where, target in sorted(set(conv.missing)):
            print(f"  {where} -> {target}")


if __name__ == "__main__":
    main()
