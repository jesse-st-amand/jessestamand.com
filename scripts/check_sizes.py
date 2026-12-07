#!/usr/bin/env python3
"""List large files in the project, so figures and data stay small.

Usage:
    python3 scripts/check_sizes.py            # warn about files over 1 MB
    python3 scripts/check_sizes.py --limit 0.3
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = {".git", "_site", ".quarto", "node_modules", ".wrangler", "crosspost", "__pycache__"}


def folder_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=float, default=1.0, help="warning threshold in MB (default 1)")
    args = parser.parse_args()
    limit = args.limit * 1024 * 1024

    large = []
    for f in ROOT.rglob("*"):
        if f.is_file() and not SKIP.intersection(f.relative_to(ROOT).parts) and f.stat().st_size > limit:
            large.append((f.stat().st_size, f.relative_to(ROOT)))

    if large:
        print(f"Files over {args.limit} MB (consider .webp/.svg, smaller dimensions, or Zenodo for data):")
        for size, path in sorted(large, reverse=True):
            print(f"  {size / 1024 / 1024:6.2f} MB  {path}")
    else:
        print(f"No files over {args.limit} MB.")

    site = ROOT / "_site"
    if site.exists():
        print(f"Rendered site (_site): {folder_size(site) / 1024 / 1024:.1f} MB")


if __name__ == "__main__":
    main()
