#!/usr/bin/env python3
"""Create a new draft post from posts/_template.

Usage:
    python3 scripts/new_post.py "My post title"
    python3 scripts/new_post.py "My post title" --slug short-name --date 2026-10-01
"""
import argparse
import datetime as dt
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "posts" / "_template"


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:60].rstrip("-") or "post"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("title", help="Post title")
    parser.add_argument("--slug", help="Short URL name (default: from title)")
    parser.add_argument("--date", default=dt.date.today().isoformat(), help="YYYY-MM-DD (default: today)")
    args = parser.parse_args()

    try:
        dt.date.fromisoformat(args.date)
    except ValueError:
        parser.error("--date must look like YYYY-MM-DD")

    folder = f"{args.date}-{slugify(args.slug or args.title)}"
    dest = ROOT / "posts" / folder
    if dest.exists():
        print(f"Already exists: {dest.relative_to(ROOT)}", file=sys.stderr)
        return 1

    shutil.copytree(TEMPLATE, dest)
    qmd = dest / "index.qmd"
    text = qmd.read_text(encoding="utf-8")
    text = (
        text.replace("__TITLE__", json.dumps(args.title, ensure_ascii=False))
        .replace("__DATE__", args.date)
        .replace("__SLUG__", folder)
    )
    qmd.write_text(text, encoding="utf-8")

    print(f"Created {qmd.relative_to(ROOT)}")
    print(f"URL once published: https://jessestamand.com/posts/{folder}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
