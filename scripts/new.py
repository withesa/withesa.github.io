#!/usr/bin/env python3
"""Buat catatan baru dari notes/_template.html.

Pakai: python3 scripts/new.py <kategori> <nama-file> [judul] [deskripsi]
"""
import re
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTES = ROOT / "notes"
TEMPLATE = NOTES / "_template.html"
SEGMENT = re.compile(r"[a-z0-9][a-z0-9-]*")


def fail(msg):
    sys.exit(f"error: {msg}")


def main():
    if len(sys.argv) < 3 or not sys.argv[1] or not sys.argv[2]:
        fail("pakai: make new CAT=<kategori> NAME=<nama-file> [TITLE=...] [DESC=...]")
    cat, name = sys.argv[1].strip("/"), sys.argv[2].removesuffix(".html")
    title = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] else name.replace("-", " ").capitalize()
    desc = sys.argv[4] if len(sys.argv) > 4 else ""

    # Lowercase slugs only: no spaces, no _ or . prefix (those are drafts), no ".."
    for part in [*cat.split("/"), name]:
        if not SEGMENT.fullmatch(part):
            fail(f"'{part}' tidak valid: pakai huruf kecil, angka, dan '-'")

    path = NOTES / cat / f"{name}.html"
    if path.exists():
        fail(f"{path.relative_to(ROOT)} sudah ada")

    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("__TITLE__", escape(title)).replace("__DESC__", escape(desc))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    print(path.relative_to(ROOT))
    if not desc:
        print('isi <meta name="description"> sebelum commit')


if __name__ == "__main__":
    main()
