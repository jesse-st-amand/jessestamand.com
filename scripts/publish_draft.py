#!/usr/bin/env python3
"""Export a draft from the Obsidian vault into this site as a Quarto post.

Usage:
    python3 scripts/publish_draft.py "<vault>/06 Drafts/My draft.md"           # hidden draft
    python3 scripts/publish_draft.py "<vault>/06 Drafts/My draft.md" --final   # publishable
    options: --date YYYY-MM-DD   --slug short-name

The first export creates posts/<date>-<slug>/ and writes `post` and `url` back
to the vault note. Later exports update that same folder, so the URL never
changes. Requires PyYAML (`pip install pyyaml`).

Draft note properties used:
    title, description, categories, image, date_modified,
    doi, lesswrong, eaforum            (added after publishing)
Properties written back to the note:
    post, url, status (staged / published), published (with --final)

Conversions: [[links]] -> text or links to published notes; ![[image]] ->
copied image; Obsidian callouts -> Quarto callouts; ==highlight== -> marked
text; %% comments %% and ^block-ids removed.
"""
import argparse
import datetime as dt
import re
import shutil
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("PyYAML is required: pip install pyyaml")

ROOT = Path(__file__).resolve().parent.parent
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".avif"}
CALLOUT_TYPES = {
    "note": "note", "info": "note", "abstract": "note", "summary": "note", "tldr": "note",
    "example": "note", "todo": "note",
    "tip": "tip", "hint": "tip", "question": "tip", "help": "tip", "faq": "tip",
    "success": "tip", "check": "tip", "done": "tip",
    "important": "important",
    "warning": "warning", "attention": "warning", "caution": "caution",
    "failure": "caution", "fail": "caution", "missing": "caution",
    "danger": "caution", "error": "caution", "bug": "caution",
}

warnings: list[str] = []


def warn(msg: str) -> None:
    warnings.append(msg)


# ---------------------------------------------------------------- helpers

def site_url() -> str:
    config = (ROOT / "_quarto.yml").read_text(encoding="utf-8")
    m = re.search(r'^\s*site-url:\s*"?([^"\s]+)"?', config, re.MULTILINE)
    return m.group(1).rstrip("/") if m else "https://jessestamand.com"


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:60].rstrip("-") or "post"


def split_front_matter(text: str) -> tuple[dict, str, str]:
    """Return (properties, raw front matter block, body)."""
    m = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n?", text, re.DOTALL)
    if not m:
        return {}, "", text
    props = yaml.safe_load(m.group(1)) or {}
    return props, m.group(0), text[m.end():]


def set_properties(text: str, updates: dict) -> str:
    """Set simple scalar properties in a note's front matter, keeping everything else as written."""
    m = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n?", text, re.DOTALL)
    lines = m.group(1).split("\n") if m else []
    for key, value in updates.items():
        rendered = f"{key}: {value}"
        for i, line in enumerate(lines):
            if re.match(rf"^{re.escape(key)}\s*:", line):
                lines[i] = rendered
                break
        else:
            lines.append(rendered)
    block = "---\n" + "\n".join(lines) + "\n---\n"
    return block + (text[m.end():] if m else text)


def find_vault_root(note: Path) -> Path:
    for parent in note.parents:
        if (parent / ".obsidian").is_dir():
            return parent
    return note.parent


def build_note_index(vault: Path) -> dict[str, Path]:
    index: dict[str, Path] = {}
    for p in vault.rglob("*"):
        if ".obsidian" in p.parts or ".trash" in p.parts or not p.is_file():
            continue
        index.setdefault(p.name.lower(), p)
        if p.suffix == ".md":
            index.setdefault(p.stem.lower(), p)
    return index


def note_url(path: Path) -> str | None:
    try:
        props, _, _ = split_front_matter(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None
    url = props.get("url")
    return str(url) if url and props.get("status") == "published" else None


# ------------------------------------------------------------- conversion

def convert_callouts(text: str) -> str:
    out, lines, i = [], text.split("\n"), 0
    header = re.compile(r"^>\s*\[!(\w+)\]([+-]?)\s*(.*)$")
    while i < len(lines):
        m = header.match(lines[i])
        if not m:
            out.append(lines[i])
            i += 1
            continue
        kind, fold, title = m.group(1).lower(), m.group(2), m.group(3).strip()
        body = []
        i += 1
        while i < len(lines) and lines[i].startswith(">"):
            body.append(re.sub(r"^>\s?", "", lines[i]))
            i += 1
        if kind in ("quote", "cite"):
            out.extend(["> " + title] if title else [])
            out.extend("> " + b for b in body)
            continue
        qtype = CALLOUT_TYPES.get(kind, "note")
        attrs = f".callout-{qtype}"
        if fold:
            attrs += f' collapse="{"true" if fold == "-" else "false"}"'
        out.append(f"::: {{{attrs}}}")
        if title:
            out.append(f"## {title}")
            out.append("")
        out.extend(body)
        out.append(":::")
    return "\n".join(out)


def convert_text(text: str, index: dict[str, Path], post_dir: Path, copied: set) -> str:
    # Protect inline code.
    codes: list[str] = []

    def stash(m):
        codes.append(m.group(0))
        return f"\x00{len(codes) - 1}\x00"

    text = re.sub(r"`[^`\n]+`", stash, text)

    # Private comments and block IDs.
    text = re.sub(r"%%.*?%%", "", text, flags=re.DOTALL)
    text = re.sub(r"[ \t]+\^[A-Za-z0-9-]+[ \t]*$", "", text, flags=re.MULTILINE)

    # Embeds: ![[file|alt-or-size]]
    def embed(m):
        target, _, extra = m.group(1).partition("|")
        target = target.split("#")[0].strip()
        path = index.get(target.lower()) or index.get(Path(target).name.lower())
        if Path(target).suffix.lower() in IMAGE_EXTS:
            if not path:
                warn(f"Image not found in vault: {target}")
                return f"<!-- missing image: {target} -->"
            dest = post_dir / path.name
            shutil.copy2(path, dest)
            copied.add(path.name)
            extra = extra.strip()
            if re.fullmatch(r"\d+(x\d+)?", extra):
                return f"![]({path.name}){{width={extra.split('x')[0]}}}"
            return f"![{extra}]({path.name})"
        warn(f"Embedded note not supported, removed: ![[{m.group(1)}]]")
        return f"<!-- embedded note removed: {target} -->"

    text = re.sub(r"!\[\[([^\]]+)\]\]", embed, text)

    # Wikilinks: [[Note#Heading|Alias]]
    def link(m):
        target, _, alias = m.group(1).partition("|")
        note_name = target.split("#")[0].strip()
        label = alias.strip() or target.replace("#", " › ").strip()
        path = index.get(note_name.lower())
        url = note_url(path) if path else None
        if url:
            return f"[{label}]({url})"
        warn(f"Link to unpublished note became plain text: [[{m.group(1)}]]")
        return label

    text = re.sub(r"\[\[([^\]]+)\]\]", link, text)

    # Highlights.
    text = re.sub(r"==(?=\S)(.+?)(?<=\S)==", r"[\1]{.mark}", text)

    text = convert_callouts(text)
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], text)


def convert_body(body: str, index: dict[str, Path], post_dir: Path) -> tuple[str, set]:
    copied: set = set()
    parts = re.split(r"(^```.*?^```[ \t]*$)", body, flags=re.MULTILINE | re.DOTALL)
    converted = [
        part if part.startswith("```") else convert_text(part, index, post_dir, copied)
        for part in parts
    ]
    body = "".join(converted)
    body = re.sub(r"[ \t]+$", "", body, flags=re.MULTILINE)
    body = re.sub(r"\n{3,}", "\n\n", body).strip() + "\n"
    return body, copied


def check_citations(body: str) -> None:
    bib = ROOT / "references.bib"
    keys = set(re.findall(r"@\w+\s*\{\s*([^,\s]+)\s*,", bib.read_text(encoding="utf-8"))) if bib.exists() else set()
    for key in sorted(set(re.findall(r"@([A-Za-z0-9_][\w:.#$%&+?<>~/-]*)", body))):
        key = key.rstrip(".:;")
        if key.split("-")[0] in {"fig", "tbl", "sec", "eq", "lst", "thm", "lem"}:
            continue  # Quarto cross-references, not citations
        if key not in keys and "." not in key:  # skip emails and similar
            warn(f"Citation key not in references.bib: {key}")


# ------------------------------------------------------------------- main

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("note", help="path to the draft note in the vault")
    parser.add_argument("--final", action="store_true", help="make the post publishable (removes draft flag)")
    parser.add_argument("--date", help="post date YYYY-MM-DD (first export only; default today)")
    parser.add_argument("--slug", help="short URL name (first export only; default from title)")
    args = parser.parse_args()

    note = Path(args.note).expanduser().resolve()
    if not note.is_file():
        sys.exit(f"Note not found: {note}")
    raw = note.read_text(encoding="utf-8")
    props, _, body = split_front_matter(raw)

    title = str(props.get("title") or note.stem)
    existing = props.get("post")
    if existing:
        folder = Path(str(existing)).name
        post_date = folder[:10]
    else:
        post_date = args.date or dt.date.today().isoformat()
        folder = f"{post_date}-{args.slug or props.get('slug') or slugify(title)}"
    try:
        dt.date.fromisoformat(post_date)
    except ValueError:
        sys.exit(f"Bad date in post folder name: {folder}")

    post_dir = ROOT / "posts" / folder
    if post_dir.exists() and not existing:
        sys.exit(f"{post_dir.relative_to(ROOT)} already exists but isn't linked to this note. Use --slug.")
    post_dir.mkdir(parents=True, exist_ok=True)

    vault = find_vault_root(note)
    content, copied = convert_body(body, build_note_index(vault), post_dir)
    check_citations(content)

    fm: dict = {"title": title}
    if props.get("description"):
        fm["description"] = str(props["description"])
    fm["date"] = post_date
    if props.get("date_modified"):
        fm["date-modified"] = str(props["date_modified"])
    categories = props.get("categories") or []
    fm["categories"] = [categories] if isinstance(categories, str) else list(categories)
    if props.get("image"):
        fm["image"] = str(props["image"])
    if not args.final:
        fm["draft"] = True
    url = f"{site_url()}/posts/{folder}/"
    if props.get("doi"):
        fm["citation"] = {"url": url, "doi": str(props["doi"])}
    links = [
        {"text": text, "href": str(props[key])}
        for key, text in (("lesswrong", "Discuss on LessWrong"), ("eaforum", "Discuss on the EA Forum"))
        if props.get(key)
    ]
    if links:
        fm["other-links"] = links

    header = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True, width=1000)
    (post_dir / "index.qmd").write_text(f"---\n{header}---\n\n{content}", encoding="utf-8")

    updates = {"post": f"posts/{folder}", "url": url, "status": "published" if args.final else "staged"}
    if args.final and not props.get("published"):
        updates["published"] = dt.date.today().isoformat()
    note.write_text(set_properties(raw, updates), encoding="utf-8")

    print(f"{'Published' if args.final else 'Staged (hidden draft)'}: {post_dir.relative_to(ROOT)}/index.qmd")
    if copied:
        print("Copied images: " + ", ".join(sorted(copied)))
    print(f"URL: {url}")
    for w in warnings:
        print(f"  warning: {w}")
    print("Next: quarto preview" + ("; then commit and push." if args.final else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
