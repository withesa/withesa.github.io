#!/usr/bin/env python3
"""Salin notes/ ke _site/ dan buat index.html, feed.xml, sitemap.xml, robots.txt, 404.html,
halaman redirect untuk catatan yang di-rename, dan cek link rusak.
Hanya butuh Python 3 dan git."""
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from email.utils import format_datetime
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote

SITE_TITLE = "WithEsa"
SITE_DESC = "Learn X WithEsa"
SITE_URL = "https://withesa.repodevs.com"
FEED_LIMIT = 50
ICON = "favicon.png"  # in static/, used as favicon and share image
ROOT = Path(__file__).resolve().parent.parent
NOTES = ROOT / "notes"
STATIC = ROOT / "static"  # copied as-is to the site root
OUT = ROOT / "_site"


class Meta(HTMLParser):
    """Read the first <title>, <meta name="description"> and <meta name="robots">."""

    def __init__(self):
        super().__init__()
        self.title, self.description, self.robots = "", "", ""
        self._in_title = self._done = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        name = (a.get("name") or "").lower()
        if tag == "title" and not self._done:
            self._in_title = True
        elif tag == "meta" and name == "description":
            self.description = self.description or (a.get("content") or "").strip()
        elif tag == "meta" and name == "robots":
            self.robots += " " + (a.get("content") or "").lower()

    def handle_endtag(self, tag):
        if tag == "title" and self._in_title:
            self._in_title, self._done = False, True

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def is_draft(rel):
    """Files or folders starting with _ or . are not published."""
    return any(part.startswith(("_", ".")) for part in rel.parts)


def warn(path, msg):
    """GitHub Actions annotation in CI, plain line locally."""
    rel = path.relative_to(ROOT).as_posix()
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::warning file={rel}::{msg}")
    else:
        print(f"peringatan: {rel}: {msg}", file=sys.stderr)


def git_dates():
    """One git call -> (added, updated, moved).
    added/updated: repo-relative path -> date. moved: old path -> current path.
    Walks history oldest first. Renames keep the added date; a pure rename
    (R100) does not count as an update."""
    r = subprocess.run(
        ["git", "-c", "core.quotePath=false", "log", "--reverse", "-M",
         "--name-status", "--format=@%as", "--", "notes"],
        cwd=ROOT, capture_output=True, text=True,
    )
    added, updated, moved, day = {}, {}, {}, ""

    def move(old, new):
        # Point earlier names of `old` to `new` as well
        for k, v in moved.items():
            if v == old:
                moved[k] = new
        moved[old] = new
        moved.pop(new, None)  # `new` is a live path again, not a redirect

    for line in r.stdout.splitlines():
        if not line:
            continue
        if line.startswith("@"):
            day = line[1:]
            continue
        f = line.split("\t")
        kind = f[0][:1]
        if kind in ("A", "M", "T") and len(f) == 2:
            added.setdefault(f[1], day)
            updated[f[1]] = day
            if kind == "A":
                moved.pop(f[1], None)
        elif kind == "D" and len(f) == 2:
            added.pop(f[1], None)
            updated.pop(f[1], None)
            for k in [k for k, v in moved.items() if v == f[1]]:
                del moved[k]
        elif kind == "R" and len(f) == 3:
            added[f[2]] = added.pop(f[1], day)
            last = updated.pop(f[1], day)
            updated[f[2]] = last if f[0] == "R100" else day
            move(f[1], f[2])
        elif kind == "C" and len(f) == 3:
            added.setdefault(f[2], day)
            updated[f[2]] = day
            moved.pop(f[2], None)
    return added, updated, moved


def collect(added, updated):
    notes = []
    for p in sorted(NOTES.rglob("*.html")):
        rel = p.relative_to(NOTES)
        if is_draft(rel):
            continue
        m = Meta()
        m.feed(p.read_text(encoding="utf-8", errors="replace"))
        title = " ".join(m.title.split())
        if not title:
            warn(p, "tidak ada <title>")
        if not m.description:
            warn(p, 'tidak ada <meta name="description">')
        key = p.relative_to(ROOT).as_posix()
        mtime = datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d")
        date = added.get(key) or mtime
        notes.append({
            "src": p,
            "url": "notes/" + quote(rel.as_posix()),
            "title": title or p.stem.replace("-", " "),
            "desc": m.description,
            "cat": rel.parent.as_posix() if len(rel.parts) > 1 else "",
            "date": date,
            "updated": updated.get(key) or date,
            "listed": "noindex" not in m.robots,
        })
    notes.sort(key=lambda n: n["title"].lower())
    notes.sort(key=lambda n: n["date"], reverse=True)
    return notes


def row(n):
    dates = n["date"] + (f" · diperbarui {n['updated']}" if n["updated"] != n["date"] else "")
    info = " · ".join(filter(None, [dates, n["cat"]]))
    desc = f"<p data-hl>{escape(n['desc'])}</p>" if n["desc"] else ""
    return (f'<li class="card" data-cat="{escape(n["cat"])}">'
            f'<a href="{escape(n["url"])}" data-hl>{escape(n["title"])}</a>'
            f"{desc}<small>{escape(info)}</small></li>")


def chips(notes):
    """Category filter buttons; empty when no note has a category.
    A parent counts the notes in its subfolders too. Subfolder buttons carry
    data-parent and are shown by the page script only when the parent is picked."""
    counts = Counter()
    for n in notes:
        parts = n["cat"].split("/") if n["cat"] else []
        for i in range(1, len(parts) + 1):
            counts["/".join(parts[:i])] += 1
    if not counts:
        return ""
    items = [f'<button type="button" data-cat="" aria-pressed="false">Semua <span>{len(notes)}</span></button>']
    for c in sorted(counts, key=lambda c: c.split("/")):
        parent, _, name = c.rpartition("/")
        cls = ' class="sub"' if parent else ""
        items.append(
            f'<button type="button"{cls} data-cat="{escape(c)}" data-parent="{escape(parent)}" '
            f'title="{escape(c)}" aria-pressed="false">{escape(name)} <span>{counts[c]}</span></button>')
    return '<nav id="cats" aria-label="Kategori">' + "".join(items) + "</nav>"


BACK_LINK = """<style>
#withesa-back {
  position: fixed; z-index: 2147483647;
  top: calc(1rem + env(safe-area-inset-top)); left: calc(1rem + env(safe-area-inset-left));
  padding: .55rem 1rem; border-radius: 999px; text-decoration: none;
  font: 500 14px/1.2 -apple-system, BlinkMacSystemFont, "SF Pro Text", system-ui, sans-serif;
  color: #1d1d1f; background: rgba(255, 255, 255, .55);
  -webkit-backdrop-filter: blur(20px) saturate(180%); backdrop-filter: blur(20px) saturate(180%);
  border: 1px solid rgba(255, 255, 255, .7);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, .7), 0 8px 24px rgba(30, 40, 80, .18);
  transition: transform .2s;
}
#withesa-back:hover { transform: translateY(-1px); }
#withesa-back:focus-visible { outline: 2px solid #0066cc; outline-offset: 2px; }
@media (prefers-color-scheme: dark) {
  #withesa-back {
    color: #f5f5f7; background: rgba(40, 44, 60, .55); border-color: rgba(255, 255, 255, .18);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, .18), 0 8px 24px rgba(0, 0, 0, .45);
  }
}
@media print { #withesa-back { display: none; } }
</style>
<a id="withesa-back" href="__HREF__">\u2190 Semua catatan</a>
"""


def share_tags(title, desc, url, kind):
    """Open Graph / Twitter tags for link previews."""
    tags = [("og:type", kind), ("og:site_name", SITE_TITLE), ("og:title", title),
            ("og:url", url), ("og:image", f"{SITE_URL}/{ICON}"), ("og:locale", "id_ID")]
    if desc:
        tags.append(("og:description", desc))
    out = [f'<meta property="{k}" content="{escape(v)}">' for k, v in tags]
    out.append('<meta name="twitter:card" content="summary">')
    return "\n".join(out)


def decorate_note(path, depth, note):
    """Add favicon and share tags to <head> when the note has none,
    and the back link right after <body>."""
    html = path.read_text(encoding="utf-8", errors="replace")
    up = "../" * depth
    head = []
    if not re.search(r"<link\b[^>]*\brel=[\"']?[^\"'>]*\bicon\b", html, re.I):
        head.append(f'<link rel="icon" type="image/png" href="{up}{ICON}">')
        head.append(f'<link rel="apple-touch-icon" href="{up}{ICON}">')
    if note and not re.search(r"<meta\b[^>]*\bproperty=[\"']?og:", html, re.I):
        head.append(share_tags(note["title"], note["desc"], f"{SITE_URL}/{note['url']}", "article"))
    if head:
        snippet = "\n".join(head) + "\n"
        m = re.search(r"</head\s*>", html, re.I)
        html = html[:m.start()] + snippet + html[m.start():] if m else snippet + html
    back = BACK_LINK.replace("__HREF__", up)
    m = re.search(r"<body\b[^>]*>", html, re.I)
    html = html[:m.end()] + back + html[m.end():] if m else html + back
    path.write_text(html, encoding="utf-8")


# Plain CSS/JS (single braces); inserted into the templates as values.
CSS = """
:root {
  color-scheme: light dark;
  --text: #1d1d1f; --muted: #4a4a50; --accent: #0066cc;
  --glass: rgba(255, 255, 255, .42); --glass-hover: rgba(255, 255, 255, .6);
  --edge: rgba(255, 255, 255, .7); --shadow: rgba(30, 40, 80, .14);
  --card: rgba(255, 255, 255, .62); --card-hover: rgba(255, 255, 255, .8);
  --bg: #eef1f8;
  --b1: #7aa7ff; --b2: #ff9bd2; --b3: #8ff0d0;
}
@media (prefers-color-scheme: dark) {
  :root {
    --text: #f5f5f7; --muted: #c2c2ca; --accent: #6cb4ff;
    --glass: rgba(40, 44, 60, .38); --glass-hover: rgba(60, 66, 90, .5);
    --edge: rgba(255, 255, 255, .18); --shadow: rgba(0, 0, 0, .45);
    --card: rgba(30, 34, 48, .62); --card-hover: rgba(46, 52, 72, .78);
    --bg: #0b0d14;
    --b1: #2f5bd6; --b2: #a3337a; --b3: #138a6a;
  }
}
* { box-sizing: border-box; }
body {
  margin: 0; min-height: 100vh; color: var(--text); background: var(--bg);
  font: 16px/1.55 -apple-system, BlinkMacSystemFont, "SF Pro Text", system-ui, sans-serif;
  -webkit-font-smoothing: antialiased;
}
/* Colored blobs behind the glass */
body::before {
  content: ""; position: fixed; inset: -20vmax; z-index: -1; filter: blur(60px);
  background:
    radial-gradient(35vmax 35vmax at 20% 25%, var(--b1), transparent 70%),
    radial-gradient(30vmax 30vmax at 80% 20%, var(--b2), transparent 70%),
    radial-gradient(40vmax 40vmax at 60% 85%, var(--b3), transparent 70%);
  opacity: .75; animation: drift 30s ease-in-out infinite alternate;
}
@keyframes drift { to { transform: translate3d(4vmax, -3vmax, 0) rotate(8deg); } }
.glass {
  position: relative; background: var(--glass);
  -webkit-backdrop-filter: blur(24px) saturate(180%); backdrop-filter: blur(24px) saturate(180%);
  border: 1px solid var(--edge);
  box-shadow: inset 0 1px 0 var(--edge), inset 0 -1px 0 rgba(255, 255, 255, .08), 0 10px 30px var(--shadow);
}
main { max-width: 46rem; margin: 0 auto; padding: 3rem 1.25rem 4rem; }
header { position: sticky; top: 1rem; z-index: 1; padding: 1.25rem; border-radius: 28px; margin-bottom: 1rem; }
h1 { margin: 0 0 .9rem; font-size: 2rem; letter-spacing: -.02em; }
input {
  font: inherit; color: inherit; width: 100%; padding: .7rem 1.1rem; border-radius: 999px; outline: none;
  background: rgba(255, 255, 255, .18); border: 1px solid var(--edge);
  box-shadow: inset 0 1px 3px rgba(0, 0, 0, .12);
  transition: box-shadow .2s, background .2s;
}
input::placeholder { color: var(--muted); }
input:focus { background: rgba(255, 255, 255, .3); box-shadow: 0 0 0 4px color-mix(in srgb, var(--accent) 35%, transparent); }
#count { margin: 0 0 .8rem 1.25rem; font-size: .9rem; color: var(--muted); }
ul { list-style: none; padding: 0; margin: 0; display: grid; gap: .8rem; }
/* Cards skip backdrop-filter: blur on every row is heavy on long lists */
.card {
  position: relative; padding: 1rem 1.25rem; border-radius: 22px;
  background: var(--card); border: 1px solid var(--edge);
  box-shadow: inset 0 1px 0 var(--edge), 0 6px 20px var(--shadow);
  transition: transform .25s, background .25s;
}
.card:hover { transform: translateY(-2px); background: var(--card-hover); }
li a { font-weight: 600; color: var(--text); text-decoration: none; overflow-wrap: anywhere; }
li a::after { content: ""; position: absolute; inset: 0; border-radius: inherit; }
li a:focus-visible { outline: none; }
li:has(a:focus-visible) { box-shadow: 0 0 0 3px var(--accent); }
li p { margin: .2rem 0; }
small { color: var(--muted); }
mark { color: inherit; background: color-mix(in srgb, var(--accent) 28%, transparent); border-radius: 4px; padding: 0 .1em; }
kbd { font: inherit; font-size: .8em; padding: 0 .35em; border: 1px solid var(--edge); border-radius: 5px; }
#cats { display: flex; gap: .5rem; overflow-x: auto; margin-top: .9rem; padding: 3px; scrollbar-width: none; }
#cats::-webkit-scrollbar { display: none; }
#cats button {
  font: inherit; font-size: .9rem; color: inherit; white-space: nowrap; cursor: pointer;
  padding: .35rem .9rem; border-radius: 999px; border: 1px solid var(--edge);
  background: rgba(255, 255, 255, .14); transition: background .2s, color .2s, box-shadow .2s;
}
#cats button.sub { border-style: dashed; }
#cats button[hidden] { display: none; }
#cats button:hover { background: var(--glass-hover); }
#cats button[aria-pressed="true"] {
  background: var(--accent); color: #fff; border: 1px solid transparent;
  box-shadow: 0 4px 14px color-mix(in srgb, var(--accent) 40%, transparent);
}
#cats button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
#cats span { font-size: .8em; opacity: .8; }
#none { text-align: center; padding: 1rem; border-radius: 22px; }
.center { min-height: 100vh; display: grid; place-items: center; padding: 1.25rem; }
.center .glass { padding: 2rem 2.5rem; border-radius: 28px; text-align: center; }
.center a { color: var(--accent); font-weight: 600; text-decoration: none; }
@media (prefers-reduced-motion: reduce) {
  body::before { animation: none; }
  li, #cats button { transition: none; }
}
"""

JS = """
const q = document.getElementById("q");
const items = [...document.querySelectorAll("#list li")];
const buttons = [...document.querySelectorAll("#cats button")];
const count = document.getElementById("count");
const none = document.getElementById("none");
const texts = items.map(li => li.textContent.toLowerCase());
// Original text of the parts that get search highlights
const marked = items.map(li => [...li.querySelectorAll("[data-hl]")].map(el => [el, el.textContent]));

// Selected category is kept in ?kategori= so the view can be shared
let cat = new URLSearchParams(location.search).get("kategori") || "";
if (!buttons.some(b => b.dataset.cat === cat)) cat = "";

const inside = (c, parent) => c === parent || c.startsWith(parent + "/");
const escRe = s => s.replace(/[.*+?^${}()|[\\]\\\\]/g, "\\\\$&");

function highlight(el, raw, re) {
  if (!re) { el.textContent = raw; return; }
  // split with a capture group: odd indexes are the matches
  el.replaceChildren(...raw.split(re).map((part, i) => {
    if (i % 2 === 0) return part;
    const m = document.createElement("mark");
    m.textContent = part;
    return m;
  }));
}

function apply() {
  const words = q.value.toLowerCase().split(/\\s+/).filter(Boolean);
  const re = words.length ? new RegExp("(" + words.map(escRe).join("|") + ")", "gi") : null;
  let shown = 0;
  items.forEach((li, i) => {
    li.hidden = (cat && !inside(li.dataset.cat, cat)) || !words.every(w => texts[i].includes(w));
    if (li.hidden) return;
    shown++;
    for (const [el, raw] of marked[i]) highlight(el, raw, re);
  });
  for (const b of buttons) {
    b.setAttribute("aria-pressed", b.dataset.cat === cat);
    // Subfolders show only while their parent (or one of its subfolders) is picked
    if ("parent" in b.dataset) b.hidden = b.dataset.parent !== "" && !(cat && inside(cat, b.dataset.parent));
  }
  const filtered = cat || words.length;
  count.textContent = filtered ? `${shown} dari ${items.length} catatan` : `${items.length} catatan`;
  none.hidden = shown > 0 || items.length === 0;
}

for (const b of buttons) b.addEventListener("click", () => {
  cat = b.dataset.cat;
  const url = new URL(location);
  cat ? url.searchParams.set("kategori", cat) : url.searchParams.delete("kategori");
  history.replaceState(null, "", url);
  apply();
});
q.addEventListener("input", apply);
// "/" focuses search, Esc clears it
document.addEventListener("keydown", e => {
  if (e.key === "/" && document.activeElement !== q && !e.ctrlKey && !e.metaKey && !e.altKey) {
    e.preventDefault();
    q.focus();
  } else if (e.key === "Escape" && document.activeElement === q) {
    q.value = "";
    apply();
    q.blur();
  }
});
apply();
"""

PAGE = """<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="alternate" type="application/rss+xml" title="{title}" href="feed.xml">
<link rel="icon" type="image/png" href="{icon}">
<link rel="apple-touch-icon" href="{icon}">
{share}
<style>{css}</style>
</head>
<body>
<main>
<header class="glass">
<h1>{title}</h1>
<input id="q" type="search" placeholder="Cari catatan (tekan /)" aria-label="Cari catatan" aria-keyshortcuts="/">
{chips}
</header>
<p id="count" role="status" aria-live="polite"></p>
<ul id="list">
{rows}
</ul>
<p id="none" class="glass" hidden>Tidak ada catatan yang cocok.</p>
</main>
<script>{js}</script>
</body>
</html>
"""

NOT_FOUND = """<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tidak ditemukan · {title}</title>
<meta name="robots" content="noindex">
<link rel="icon" type="image/png" href="/{icon}">
<style>{css}</style>
</head>
<body>
<div class="center">
<div class="glass">
<h1>404</h1>
<p>Halaman ini tidak ada atau sudah dipindah.</p>
<p><a href="/">\u2190 Semua catatan</a></p>
</div>
</div>
</body>
</html>
"""


REDIRECT = """<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<title>Dipindah</title>
<meta name="robots" content="noindex">
<link rel="canonical" href="{abs}">
<meta http-equiv="refresh" content="0; url={href}">
<script>location.replace("{href}" + location.hash)</script>
</head>
<body><p>Catatan ini sudah dipindah ke <a href="{href}">{href}</a>.</p></body>
</html>
"""


def write_redirects(moved):
    """Stub page at each old note path that points to its current path.
    Returns site path (e.g. notes/a.html) -> current URL path."""
    out = {}
    for old, new in sorted(moved.items()):
        if not (old.startswith("notes/") and old.endswith(".html")):
            continue
        if is_draft(Path(new).relative_to("notes")) or not (ROOT / new).is_file():
            continue
        target = OUT / old
        if target.exists():  # a real note lives there now
            continue
        href = "/" + quote(new)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(REDIRECT.format(href=escape(href), abs=escape(SITE_URL + href)), encoding="utf-8")
        out[old] = href
    return out


class Links(HTMLParser):
    """Collect href/src values from tags that load or link to a page or file."""
    ATTRS = {"a": "href", "link": "href", "img": "src", "script": "src", "iframe": "src",
             "source": "src", "video": "src", "audio": "src", "track": "src"}

    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        want = self.ATTRS.get(tag)
        for k, v in attrs:
            if v and (k == want or (tag == "video" and k == "poster")):
                self.urls.append(v.strip())


def check_links(notes, redirects):
    """Warn about relative links in notes that point to missing files or old URLs."""
    site = OUT.resolve()
    for n in notes:
        src = n["src"]
        base = OUT / "notes" / src.relative_to(NOTES).parent
        parser = Links()
        parser.feed(src.read_text(encoding="utf-8", errors="replace"))
        for url in parser.urls:
            if not url or url.startswith(("#", "//")) or re.match(r"[a-z][a-z0-9+.-]*:", url, re.I):
                continue
            path = unquote(url.split("#", 1)[0].split("?", 1)[0])
            if not path:
                continue
            target = Path(os.path.normpath(OUT / path.lstrip("/") if path.startswith("/") else base / path))
            if path.endswith("/") or target.is_dir():
                target = target / "index.html"
            if not target.resolve().is_relative_to(site):
                warn(src, f"link keluar dari situs: {url}")
                continue
            key = target.resolve().relative_to(site).as_posix()
            if key in redirects:
                warn(src, f"link ke URL lama {url}, ganti ke {redirects[key]}")
            elif not target.exists():
                warn(src, f"link rusak: {url}")


def rss_date(day):
    return format_datetime(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc))


def feed(notes):
    items = []
    for n in notes[:FEED_LIMIT]:
        link = f"{SITE_URL}/{n['url']}"
        items.append(
            f"<item><title>{escape(n['title'])}</title><link>{escape(link)}</link>"
            f"<guid>{escape(link)}</guid><pubDate>{rss_date(n['date'])}</pubDate>"
            + (f"<category>{escape(n['cat'])}</category>" if n["cat"] else "")
            + (f"<description>{escape(n['desc'])}</description>" if n["desc"] else "")
            + "</item>")
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
            f"<title>{escape(SITE_TITLE)}</title><link>{SITE_URL}/</link>"
            f"<description>{escape(SITE_DESC)}</description><language>id</language>"
            f'<atom:link href="{SITE_URL}/feed.xml" rel="self" type="application/rss+xml"/>'
            + "\n".join(items) + "</channel></rss>\n")


def sitemap(notes):
    urls = [f"<url><loc>{SITE_URL}/</loc></url>"]
    urls += [f"<url><loc>{escape(SITE_URL + '/' + n['url'])}</loc><lastmod>{n['updated']}</lastmod></url>"
             for n in notes]
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(urls) + "\n</urlset>\n")


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    skip = lambda d, names: [n for n in names if n.startswith(("_", "."))]
    if STATIC.is_dir():
        shutil.copytree(STATIC, OUT, ignore=skip, dirs_exist_ok=True)
    shutil.copytree(NOTES, OUT / "notes", ignore=skip)
    added, updated, moved = git_dates()
    notes = collect(added, updated)
    by_url = {n["url"]: n for n in notes}
    for p in (OUT / "notes").rglob("*.html"):
        rel = p.relative_to(OUT)
        decorate_note(p, len(rel.parts) - 1, by_url.get(quote(rel.as_posix())))
    listed = [n for n in notes if n["listed"]]
    (OUT / "index.html").write_text(PAGE.format(
        title=escape(SITE_TITLE), desc=escape(SITE_DESC), css=CSS, js=JS, icon=ICON,
        share=share_tags(SITE_TITLE, SITE_DESC, f"{SITE_URL}/", "website"),
        chips=chips(listed), rows="\n".join(map(row, listed))), encoding="utf-8")
    (OUT / "404.html").write_text(
        NOT_FOUND.format(title=escape(SITE_TITLE), css=CSS, icon=ICON), encoding="utf-8")
    (OUT / "feed.xml").write_text(feed(listed), encoding="utf-8")
    (OUT / "sitemap.xml").write_text(sitemap(listed), encoding="utf-8")
    (OUT / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")
    redirects = write_redirects(moved)
    check_links(notes, redirects)
    hidden = len(notes) - len(listed)
    print(f"{len(listed)} catatan" + (f" (+{hidden} noindex)" if hidden else "")
          + (f", {len(redirects)} redirect" if redirects else "") + f" -> {OUT}")


if __name__ == "__main__":
    main()
