#!/usr/bin/env python3
"""Make a forum-ready Markdown copy of a post for LessWrong or the EA Forum.

Usage:
    python3 scripts/crosspost.py posts/2026-10-01-my-post

Writes crosspost/<post-folder>.md (not committed). Paste it into the forum's
Markdown editor (enable it in your forum account settings), and paste the
title into the title field.

What it does:
  - renders the post to GitHub-flavoured Markdown with Quarto, with citations
    and the reference list written out;
  - converts math to $...$ / $$...$$, which both forums understand;
  - turns relative image links into full URLs on jessestamand.com, so figures
    load from your site (publish the post before crossposting);
  - adds a "Crossposted from" line linking to the original.

Posts with executable code are re-run during this conversion.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def site_url() -> str:
    config = (ROOT / "_quarto.yml").read_text(encoding="utf-8")
    match = re.search(r'^\s*site-url:\s*"?([^"\s]+)"?', config, re.MULTILINE)
    if not match:
        sys.exit("Could not find site-url in _quarto.yml")
    return match.group(1).rstrip("/")


def front_matter_value(text: str, key: str) -> str:
    match = re.search(rf'^{key}:\s*(.+)$', text, re.MULTILINE)
    if not match:
        return ""
    value = match.group(1).strip()
    if value.startswith('"'):
        try:
            return json.loads(value)
        except ValueError:
            pass
    return value.strip('"').strip("'")


def absolutize(md: str, base: str) -> str:
    def fix(url: str) -> str:
        if re.match(r"^(https?:|mailto:|#|/)", url):
            return url
        # Figures produced by code cells live under figure-html on the site.
        return base + url.replace("figure-commonmark", "figure-html")

    md = re.sub(r"(!\[[^\]]*\]\()([^)\s]+)", lambda m: m.group(1) + fix(m.group(2)), md)
    md = re.sub(r'(<img[^>]*\ssrc=")([^"]+)', lambda m: m.group(1) + fix(m.group(2)), md)
    return md


def normalize_math(md: str) -> str:
    # ```math blocks -> $$ ... $$
    md = re.sub(r"```\s*math\n(.*?)\n```", lambda m: f"$$\n{m.group(1).strip()}\n$$", md, flags=re.DOTALL)
    # $`x`$ -> $x$
    md = re.sub(r"\$`(.+?)`\$", r"$\1$", md)
    return md


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    post_dir = (ROOT / sys.argv[1]).resolve() if not Path(sys.argv[1]).is_absolute() else Path(sys.argv[1])
    source = post_dir / "index.qmd"
    if not source.exists():
        sys.exit(f"No index.qmd in {post_dir}")
    if shutil.which("quarto") is None:
        sys.exit("Quarto is not installed or not on PATH")

    text = source.read_text(encoding="utf-8")
    title = front_matter_value(text, "title")
    base = f"{site_url()}/posts/{post_dir.name}/"

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / post_dir.name
        shutil.copytree(post_dir, work)
        cmd = [
            "quarto", "render", "index.qmd", "--to", "gfm",
            "-M", f"bibliography:{ROOT / 'references.bib'}",
            "-M", "wrap:none",
        ]
        result = subprocess.run(cmd, cwd=work, capture_output=True, text=True)
        if result.returncode != 0:
            print(result.stdout, result.stderr, sep="\n", file=sys.stderr)
            return result.returncode
        md = (work / "index.md").read_text(encoding="utf-8")

    # Drop any front matter or title heading; the forum has its own title field.
    md = re.sub(r"\A---\n.*?\n---\n", "", md, flags=re.DOTALL).lstrip()
    if title:
        md = re.sub(rf"\A#\s+{re.escape(title)}\s*\n", "", md).lstrip()

    md = normalize_math(absolutize(md, base))
    header = f"*Crossposted from [{site_url().split('//')[-1]}]({base}).*\n\n"

    out_dir = ROOT / "crosspost"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"{post_dir.name}.md"
    out.write_text(header + md, encoding="utf-8")

    print(f"Title: {title}")
    print(f"Wrote {out.relative_to(ROOT)}")
    print("Check the result in the forum's preview before posting.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
