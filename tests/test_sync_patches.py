"""The Lantern sync keeps Portable's embedding switch and drops Prepper Disk wording."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_sync():
    spec = importlib.util.spec_from_file_location("sync_from_lantern", ROOT / "scripts" / "sync_from_lantern.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SNIPPET = """\
SEM_TIMEOUT = 6
SEM_INSTRUCT = "x"
LAST_SEM = {"used": False}

def _embed(texts):
    import json as _j, urllib.request as _u
    body = _j.dumps({"model": "embed", "input": texts}).encode()
    req = _u.Request("http://127.0.0.1:8081/v1/embeddings", body, {"Content-Type": "application/json"})
    return body

def semantic_rerank(question, items):
    LAST_SEM.update(used=False, ms=0, error="")
    head = items
# owners-manual|prepperdisk|lantern
"""


def test_embed_patch_is_local_and_idempotent():
    mod = load_sync()
    once = mod.portable_patches("ask/retrieve.py", SNIPPET)
    assert "prepperdisk" not in once
    assert "127.0.0.1:8081" not in once
    assert "EMBED_URL" in once
    assert "if not EMBED_URL" in once
    twice = mod.portable_patches("ask/retrieve.py", once)
    assert twice == once
    assert mod.portable_patches("ask/app.py", "prepperdisk|") == "prepperdisk|"


def test_synced_retrieve_keeps_lantern_boost_and_drops_fixed_kiwix_port():
    mod = load_sync()
    live = (ROOT / "upstream" / "ask" / "retrieve.py").read_text(encoding="utf-8")
    assert mod.portable_patches("ask/retrieve.py", live) == live
    snippet = '''\
import os, re, sqlite3
def _book_ids():
    xml = open(LIBRARY_XML).read()
    books = {}
    books[a["id"]] = (a.get("name", ""), a.get("title", ""), a.get("language", ""))
    return books

def _lantern_body(r):
    html = urllib.request.urlopen("http://127.0.0.1:8099" + link, timeout=4).read(60)
'''
    patched = mod.portable_patches("ask/retrieve.py", snippet)
    assert "def _xml_attr(" in patched
    assert 'html.unescape' in patched
    assert "_xml_attr(a.get(\"title\"" in patched or "_xml_attr(a.get(\"name\"" in patched
    assert 'urlopen("http://127.0.0.1:8099" + link' not in patched
    assert "def _article_url(" in patched
    assert "urlopen(_article_url(link), timeout=4)" in patched
    assert mod.portable_patches("ask/retrieve.py", patched) == patched


def test_portable_upstream_rewrites_dead_pdf_and_citation_links():
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import portable_upstream as pu

    html = pu.patch_html(
        "web/guides/index.html",
        '<a href="/california/cdc-make-water-safe-during-emergency.pdf">CDC</a>'
        '<a href="/technical/">Technical manuals and official load data</a>'
        "<h2>Already on this box</h2>\n<ul>\n  <li>old</li>\n</ul>",
    )
    assert "/california/" not in html or ".pdf" not in html
    assert 'href="/guides/water.html"' in html
    assert 'href="/library/"' in html
    twice = pu.patch_html("web/guides/index.html", html)
    assert twice == html

    ask = pu.patch_ask_app(
        'return {"title":"CDC/EPA emergency water disinfection (bleach)","book":"Quick reference","link":"/ask.html","page":None,"excerpt":BLEACH_CARD}\n'
        "    busy = _lock.locked()\n    kind = _job_kind if busy else None\n"
    )
    assert "/guides/water.html" in ask
    assert "/ask.html" not in ask
    assert "_job_kind is not None" in ask
    assert pu.patch_ask_app(ask) == ask


def test_apply_tree_is_idempotent_on_the_vendored_upstream():
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import portable_upstream as pu

    before = {}
    web = ROOT / "upstream" / "web"
    for path in list(web.rglob("*.html")) + [ROOT / "upstream" / "ask" / "app.py"]:
        before[path] = path.read_text(encoding="utf-8")
    pu.apply_tree(ROOT / "upstream")
    for path, text in before.items():
        assert path.read_text(encoding="utf-8") == text, path
