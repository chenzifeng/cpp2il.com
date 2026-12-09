"""Publish generated dist locale directories to the repository root preview.

The documented deployment artifact is dist/. This mirror exists so a plain
static preview of the repository root (for example ``npx serve``) resolves
``/<locale>/`` URLs instead of returning 404.
"""
import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sync(root=ROOT, dist=None):
    root = Path(root)
    dist = Path(dist) if dist else root / "dist"
    langs = json.loads((root / "config" / "languages.json").read_text(encoding="utf-8"))
    copied = []
    for meta in langs:
        prefix = meta.get("prefix", "")
        if not prefix or meta.get("code") == "en":
            continue
        source = dist / prefix
        if not source.is_dir():
            continue
        shutil.copytree(source, root / prefix, dirs_exist_ok=True)
        copied.append(prefix)
    for name in ("news.xml", "sitemap-news.xml"):
        source = dist / "public" / name
        if source.is_file():
            shutil.copy2(source, root / name)
    return copied


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--dist", type=Path)
    args = parser.parse_args()
    published = sync(args.root, args.dist)
    print(f"Published {len(published)} locale directories to the repository root")
