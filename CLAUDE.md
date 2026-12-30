# CLAUDE.md

Static notes site for the `withesa` GitHub org, served at https://withesa.repodevs.com (custom domain, set in repo Pages settings; no CNAME file needed with Actions deploy) via GitHub Pages (Actions).

## Structure

- `notes/<category>/<name>.html`: single-file HTML notes. Folder path = category (subfolders allowed).
- `scripts/build.py`: copies `notes/` to `_site/` and generates `index.html`, `404.html`, `feed.xml`, `sitemap.xml`, `robots.txt`. Python 3 stdlib + git only, no dependencies.
- `notes/_template.html`: Liquid Glass starter for new notes (draft, not published). `__TITLE__` / `__DESC__` are filled by `scripts/new.py`.
- `scripts/new.py`: creates a note from the template; slugs must be lowercase `a-z0-9-`, refuses to overwrite.
- `static/`: copied as-is to the site root. `static/favicon.png` is the withesa org avatar (256px), used as favicon and share image.
- `.github/workflows/pages.yml`: builds and deploys on push to `main`.
- `_site/`: build output, gitignored.

## Commands

- `make start`: build and serve at http://localhost:8000 (`PORT=9000` to change).
- `make build`: build only.
- `make clean`: remove `_site/`.
- `make new CAT=python/django NAME=orm-tips [TITLE="..."] [DESC="..."]`: new note from the template.

## Build rules

- Index uses each note's `<title>`, `<meta name="description">`, category folder, first commit date and last commit date (both fall back to file mtime when uncommitted).
- Dates and renames come from one `git log` call (`git_dates`). Renames keep the added date; a pure rename (R100) is not an update.
- Renamed notes: every old path gets a redirect stub (`REDIRECT`: meta refresh + JS, keeps `#hash`, `noindex`, canonical) to the current path. Rename chains collapse to the latest path. No stub when the note was deleted, is now a draft, or a real file took the old path.
- Sorted by added date (newest first), then title. "diperbarui <date>" is shown when the last commit date differs.
- Drafts: any file or folder starting with `_` or `.` is not published at all.
- Unlisted: `<meta name="robots" content="noindex">` is published but left out of index, feed and sitemap.
- `robots.txt` only allows all and points to the sitemap. Don't `Disallow` noindex notes: crawlers then can't see the noindex tag.
- Link check (`check_links`): relative `href`/`src` in each published note must resolve inside `_site`. Warns on missing targets (including drafts), links leaving the site, and links to an old (redirected) URL with the new one to use. External, `#`, `mailto:` etc. are skipped.
- Missing `<title>` or description, and link problems, print a warning (`::warning` annotation in GitHub Actions). It does not fail the build.
- Renaming a file changes its URL; the old URL redirects (see above).
- Every built note gets favicon links (only if it has no `rel=icon`) and Open Graph/Twitter tags from its title and description (only if it has no `og:` tag), inserted before `</head>`.
- Index has `og:type=website` share tags; 404 uses `/favicon.png`.
- Config at the top of `scripts/build.py`: `SITE_TITLE`, `SITE_DESC`, `SITE_URL`, `FEED_LIMIT`, `ICON`.

## Index features

- Search: all words must match; matches are highlighted with `<mark>` in title and description. `/` focuses search, `Esc` clears it.
- Result count in `#count` (`aria-live`), e.g. "2 dari 6 catatan".
- Category filter: pill buttons under the search box, combined with search. Top-level categories are always shown. A subfolder button (`.sub`, label is the last segment) is shown only while its parent or one of its subfolders is selected. A parent includes its subfolders (`python` includes `python/django`) and its count includes them. Selected category is stored in `?kategori=<name>`. Hidden when no note has a category.

## Style

- Default style is Apple Liquid Glass, for the index page and for new notes unless told otherwise:
  - translucent panels with `backdrop-filter: blur() saturate()`, light top edge highlight, soft shadow
  - blurred colored gradient blobs behind the glass
  - large rounded corners, pill-shaped inputs
  - SF / system font stack
  - light and dark mode via `prefers-color-scheme`
  - respect `prefers-reduced-motion`
- Index and 404 CSS is the `CSS` constant, page script is `JS`, both plain (single braces). They are passed into the `PAGE` / `NOT_FOUND` `str.format` templates as values, so only the templates need doubled braces.
- Reuse the `.glass` class and the CSS variables in `:root` instead of adding new colors. `--muted` is a solid color for contrast; don't make it translucent.
- Only single panels (header, empty state, 404 box) use `.glass` with `backdrop-filter`. List rows use `.card` (translucent fill, no blur) to stay fast on long lists.
- At build time every note in `_site/notes` gets a floating glass "← Semua catatan" link (fixed top-left) (`BACK_LINK`), inserted after `<body>`. Source files in `notes/` are not changed.
- Notes stay self-contained: inline CSS/JS, no external build step.
- UI text is in Indonesian (`lang="id"`). Code comments in English.
