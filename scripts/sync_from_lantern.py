#!/usr/bin/env python3
"""Copy the shared parts of Lantern into upstream/ and make their hard-coded Pi paths configurable.

Usage:  python scripts/sync_from_lantern.py /path/to/Lantern            (a checkout of github.com/rhammersmith/Lantern)

Lantern is the source of truth for the Ask app, retrieval, Preparedness Coach and the web pages. This script copies a
fixed list of files and applies small, exact text edits (each must match exactly once, or the sync stops), so a
change upstream that breaks an edit is caught instead of silently shipped. Nothing under upstream/ is edited by hand.
See docs/SYNC.md.
"""
import json, os, re, shutil, subprocess, sys
from pathlib import Path

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "../lantern").resolve()
DST = Path(__file__).resolve().parent.parent / "upstream"

COPY_DIRS = {  # source dir -> dest dir (whole tree, minus EXCLUDE)
    "web": "web", "california": "web/california", "prep": "prep", "content/quick-reference": "content/quick-reference",
}
COPY_FILES = [
    "ask/app.py", "ask/retrieve.py", "ask/addrsearch.py", "ask/online.py", "ask/ask_config.json",
    "routing/build_places.py", "routing/build_address_index.py", "routing/nad_extract.py",
    "routing/county_fetch.py", "routing/arcgis_fetch.py",
    "supplies/build_supplies.py", "supplies/supplies_data.py", "LICENSE", "docs/ADDRESSES.md",
]
# Pi-only or not part of the portable edition
EXCLUDE = [r"(^|/)__pycache__(/|$)", r"\.pyc$", r"^web/index\.html$", r"^web/help\.html$", r"^web/map\.html$",
           r"^web/maps(/|$)", r"^web/books(/|$)", r"\.service$", r"nginx-.*\.conf$", r"\.pmtiles$", r"\.pdf$"]

def env(name, default_literal):
    return f'os.environ.get("{name}", {default_literal})'

EDITS = {
    "ask/app.py": [
        ('LLM = "http://127.0.0.1:8081"', 'LLM = ' + env("LANTERN_LLM_URL", '"http://127.0.0.1:8081"')),
        ('KIWIX_HOST = "http://127.0.0.1:8099"', 'KIWIX_HOST = ' + env("LANTERN_KIWIX_HOST", '"http://127.0.0.1:8099"')),
        ('GH = "http://127.0.0.1:8989"', 'GH = ' + env("LANTERN_GH_URL", '"http://127.0.0.1:8989"')),
        ('PDF_DB = "/srv/prepper/index/pdf.db"', 'PDF_DB = ' + env("LANTERN_PDF_DB", '"/srv/prepper/index/pdf.db"')),
        ('PLACES_DB = "/srv/prepper/routing/places.db"', 'PLACES_DB = ' + env("LANTERN_PLACES_DB", '"/srv/prepper/routing/places.db"')),
        ('MAP_ZIM = "maps_en_united-states-of-america_2026-06"', 'MAP_ZIM = ' + env("LANTERN_MAP_ZIM", '"maps_en_united-states-of-america_2026-06"')),
        ('CFG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ask_config.json")',
         'CFG_PATH = ' + env("LANTERN_ASK_CONFIG", 'os.path.join(os.path.dirname(os.path.abspath(__file__)), "ask_config.json")')),
    ],
    "ask/retrieve.py": [
        ("import re, sqlite3, urllib.parse, urllib.request", "import os, re, sqlite3, urllib.parse, urllib.request"),
        ('LLM = "http://127.0.0.1:8080/v1/chat/completions"', 'LLM = ' + env("LANTERN_LLM_CHAT", '"http://127.0.0.1:8080/v1/chat/completions"')),
        ('KIWIX = "http://127.0.0.1:8099/library"', 'KIWIX = ' + env("LANTERN_KIWIX", '"http://127.0.0.1:8099/library"')),
        ('PDF_DB = "/srv/prepper/index/pdf.db"', 'PDF_DB = ' + env("LANTERN_PDF_DB", '"/srv/prepper/index/pdf.db"')),
        ('LIBRARY_XML = "/srv/prepper/library.xml"', 'LIBRARY_XML = ' + env("LANTERN_LIBRARY_XML", '"/srv/prepper/library.xml"')),
    ],
    "ask/addrsearch.py": [
        ("import math, re, sqlite3", "import math, os, re, sqlite3"),
        ('DB_PATH = "/srv/prepper/routing/addresses.db"', 'DB_PATH = ' + env("LANTERN_ADDRESSES_DB", '"/srv/prepper/routing/addresses.db"')),
    ],
    "routing/build_places.py": [
        ('PBF = "/srv/prepper-data/osm/california-latest.osm.pbf"', 'PBF = ' + env("LANTERN_PBF", '"/srv/prepper-data/osm/california-latest.osm.pbf"')),
        ('DB = "/srv/prepper/routing/places.db"', 'DB = ' + env("LANTERN_PLACES_DB", '"/srv/prepper/routing/places.db"')),
        ('tempfile.TemporaryDirectory(dir="/srv/prepper/routing")', 'tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(DB)))'),
    ],
    "routing/build_address_index.py": [
        ('sys.path.insert(0, "/srv/prepper/ask")', 'sys.path.insert(0, os.environ.get("LANTERN_ASK_DIR", "/srv/prepper/ask"))'),
    ],
}

def portable_patches(rel, text):
    """Keep Portable behavior when a newer Lantern tree is copied in.

    These are no-ops when the source doesn't have the matching text, so an older Lantern checkout still syncs.
    """
    if rel != "ask/retrieve.py":
        return text
    text = text.replace("prepperdisk|", "")
    text = text.replace(
        'urlopen(KIWIX + "/catalog/v2/entries?count=-1", timeout=10)',
        'urlopen(KIWIX + "/catalog/v2/entries?count=-1", timeout=2)',
    )
    old_books = "def _book_ids():\n    xml = open(LIBRARY_XML).read()\n"
    new_books = ("def _book_ids():\n"
                 "    try:\n"
                 "        xml = open(LIBRARY_XML, encoding=\"utf-8\").read()\n"
                 "    except OSError:\n"
                 "        return {}\n")
    if old_books in text:
        text = text.replace(old_books, new_books, 1)
    old_ids = (
        'ENG_IDS = [i for i, (n, _, l) in BOOKS.items() if l == "eng" and not n.startswith(ASK_SKIP)]\n'
        'OTHER_IDS = [i for i, (n, _, l) in BOOKS.items() if l != "eng" and not n.startswith(ASK_SKIP)]\n'
    )
    if "def classify_ids(" not in text and old_ids in text:
        text = text.replace(old_ids, '''def classify_ids(books=None):
    """English and other book ids for general Ask search. Topic shelves still reach skipped books by name."""
    books = BOOKS if books is None else books
    eng, other = [], []
    for i, (n, _, lang) in books.items():
        if n.startswith(ASK_SKIP):
            continue
        (eng if lang == "eng" else other).append(i)
    return eng, other

ENG_IDS, OTHER_IDS = classify_ids()
''', 1)
    old_req = 'req = _u.Request("http://127.0.0.1:8081/v1/embeddings", body, {"Content-Type": "application/json"})'
    if old_req in text:
        if "EMBED_URL = " not in text:
            text = text.replace(
                "SEM_TIMEOUT = 6\n",
                "SEM_TIMEOUT = 6\n"
                'EMBED_URL = os.environ.get("LANTERN_EMBED_URL", "")  # empty: keyword order, no request\n'
                'EMBED_MODEL = os.environ.get("LANTERN_EMBED_MODEL", "embed")\n',
                1,
            )
        text = text.replace(old_req, 'req = _u.Request(EMBED_URL, body, {"Content-Type": "application/json"})', 1)
        text = text.replace('{"model": "embed", "input": texts}', '{"model": EMBED_MODEL, "input": texts}', 1)
        needle = 'LAST_SEM.update(used=False, ms=0, error="")\n'
        if "if not EMBED_URL:" not in text and needle in text:
            text = text.replace(needle, needle + "    if not EMBED_URL:\n        return items\n", 1)
        head = "def _embed(texts):\n    import json as _j, urllib.request as _u\n"
        guard = "def _embed(texts):\n    if not EMBED_URL:\n        raise RuntimeError(\"embeddings off\")\n    import json as _j, urllib.request as _u\n"
        if head in text:
            text = text.replace(head, guard, 1)
        old_c = ("# 2026-12-11 semantic re-rank: when the Dell is on, its Qwen3-Embedding model re-orders the top keyword hits\n"
                 "# by meaning (through llmgate, model \"embed\"). If the Dell is off or slow, the keyword order is kept.\n")
        new_c = ("# Optional semantic re-rank. LANTERN_EMBED_URL is set only while a local embedding server is running.\n"
                 "# When it is empty, Ask keeps keyword order immediately (no request and no wait).\n")
        text = text.replace(old_c, new_c)
    # library.xml is read as text. "&amp;" in a title must become "&" or "Lantern Radio & Comms"
    # never matches the kiwix-serve book title and the hit keeps the display title as its name.
    old_assign = 'books[a["id"]] = (a.get("name", ""), a.get("title", ""), a.get("language", ""))'
    new_assign = 'books[a["id"]] = (_xml_attr(a.get("name", "")), _xml_attr(a.get("title", "")), a.get("language", ""))'
    if "def _xml_attr(" not in text and old_assign in text:
        if not re.search(r"(?m)^import html$", text):
            text = text.replace("import os, re, sqlite3", "import html\nimport os, re, sqlite3", 1)
        helper = (
            "def _xml_attr(value):\n"
            '    """library.xml is scanned as text, so "&amp;" would stay escaped and miss the title-to-name map."""\n'
            "    return html.unescape(value or \"\")\n\n"
        )
        text = text.replace("def _book_ids():\n", helper + "def _book_ids():\n", 1)
        text = text.replace(old_assign, new_assign, 1)
    # A Lantern tree that already has the pack boost may fetch article text from a fixed kiwix port.
    # Portable serves the library under KIWIX (url root /library) on whatever port the drive picked.
    old_fetch = 'urllib.request.urlopen("http://127.0.0.1:8099" + link, timeout=4)'
    if old_fetch in text:
        text = text.replace(old_fetch, "urllib.request.urlopen(_article_url(link), timeout=4)", 1)
        if "def _article_url(" not in text:
            article = (
                "def _article_url(link):\n"
                '    """Article URL on this machine\'s kiwix-serve. KIWIX includes the library root."""\n'
                "    link = (link or \"\").strip()\n"
                "    if link.startswith((\"http://\", \"https://\")):\n"
                "        return link\n"
                "    parts = urllib.parse.urlsplit(KIWIX)\n"
                "    origin = urllib.parse.urlunsplit((parts.scheme, parts.netloc, \"\", \"\", \"\"))\n"
                "    root = (parts.path or \"\").rstrip(\"/\")\n"
                "    if not link.startswith(\"/\"):\n"
                "        link = \"/\" + link\n"
                "    if root and not (link == root or link.startswith(root + \"/\")):\n"
                "        link = root + link\n"
                "    return origin + link\n\n"
            )
            anchor = "def _lantern_body(" if "def _lantern_body(" in text else "def semantic_rerank("
            text = text.replace(anchor, article + anchor, 1)
    return text


def excluded(rel):
    return any(re.search(p, rel) for p in EXCLUDE)

def main():
    if not (SRC / "ask" / "app.py").exists():
        sys.exit(f"not a Lantern checkout: {SRC}")
    if DST.exists():
        shutil.rmtree(DST)
    copied = []
    for s, d in COPY_DIRS.items():
        for p in sorted((SRC / s).rglob("*")):
            if p.is_dir(): continue
            rel_src = p.relative_to(SRC).as_posix()
            rel = (Path(d) / p.relative_to(SRC / s)).as_posix()
            if excluded(rel_src) or excluded(rel): continue
            (DST / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(p, DST / rel); copied.append(rel)
    for f in COPY_FILES:
        (DST / f).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(SRC / f, DST / f); copied.append(f)
    for f, edits in EDITS.items():
        t = (DST / f).read_text()
        for old, new in edits:
            n = t.count(old)
            if n != 1:
                sys.exit(f"sync edit failed in {f}: expected 1 match, found {n}: {old!r}")
            t = t.replace(old, new)
        (DST / f).write_text(portable_patches(f, t))
    # Places data: OpenStreetMap entries only (drop the owner's hand-added, non-OSM entries and notes).
    sj = DST / "web/supplies/supplies.json"
    d = json.loads(sj.read_text())
    before = len(d.get("places", []))
    d["places"] = [pl for pl in d.get("places", []) if str(pl[0])[:1] in ("n", "w", "r")]
    d["notes"] = {}
    d["source"] = (d.get("source") or "") + " Data (c) OpenStreetMap contributors, ODbL 1.0."
    sj.write_text(json.dumps(d, separators=(",", ":")))
    # Pages: links to the Pi-only map page go to Routes instead.
    for p in (DST / "web").rglob("*.html"):
        t = p.read_text()
        t2 = t.replace('href="/map.html"', 'href="/routes.html"')
        if t2 != t: p.write_text(t2)
    commit = subprocess.run(["git", "-C", str(SRC), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    (DST / "UPSTREAM.json").write_text(json.dumps({"repo": "https://github.com/rhammersmith/Lantern", "commit": commit,
                                                   "files": len(copied), "places_items": [before, len(d["places"])]}, indent=1) + "\n")
    print(f"synced {len(copied)} files from Lantern {commit[:7]} into {DST}; places {before} -> {len(d['places'])} (OSM only)")

if __name__ == "__main__":
    main()
