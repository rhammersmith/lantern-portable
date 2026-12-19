"""Crawl every HTML page the gateway serves and require internal links to resolve."""
import os
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlparse

import pytest
from starlette.testclient import TestClient

from portable import paths
from portable.gateway import Gateway

ROOT = Path(__file__).resolve().parents[1]


class _Svc:
    def __init__(self, name):
        self.name = name
        self.state = "not_installed"
        self.detail = "not installed"
        self.url = "http://127.0.0.1:9"
        self.backend = None
        self.tried = set()
        self.use_draft = True

    def status(self):
        return {"name": self.name, "title": self.name, "state": self.state, "detail": self.detail}

    def start(self):
        pass

    def stop(self):
        pass

    def restart(self):
        pass

    def not_installed_text(self):
        return self.detail


class _Mgr:
    def __init__(self):
        self.kiwix = _Svc("library")
        self.ai = _Svc("ai")
        self.embed = _Svc("embed")
        self.routes = _Svc("routes")
        self.all = [self.kiwix, self.ai, self.embed, self.routes]
        self.on_change = []

    def library_changed(self):
        pass

    def by_name(self, name):
        return next((s for s in self.all if s.name == name), None)


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if data.get("id"):
            self.ids.add(data["id"])
        for attr in ("href", "src", "action", "poster"):
            if data.get(attr):
                self.refs.append(data[attr])


def _html_seeds():
    seeds = ["/", "/ask.html", "/chat.html", "/translate", "/library/", "/routes.html",
             "/supplies/", "/prep/", "/guides/", "/guides/es/", "/california/",
             "/downloads.html", "/settings.html", "/status.html", "/about.html",
             "/map.html", "/places", "/prep", "/admin", "/help.html"]
    for folder in (ROOT / "upstream" / "web", ROOT / "portable" / "web"):
        for path in folder.rglob("*.html"):
            rel = path.relative_to(folder).as_posix()
            seeds.append("/" + rel)
            if rel.endswith("index.html"):
                seeds.append("/" + rel[: -len("index.html")])
    return list(dict.fromkeys(seeds))


@pytest.fixture
def client():
    paths.ensure_dirs()
    os.makedirs(os.path.dirname(paths.data_path(paths.settings()["places_db"])) or ".", exist_ok=True)
    gw = Gateway(_Mgr(), "test-token")
    gw.port = 80
    with TestClient(gw, base_url="http://127.0.0.1") as c:
        yield c


def _get(client, path):
    return client.get(path, headers={"Host": "127.0.0.1:80"}, follow_redirects=True)


def test_every_internal_href_and_src_resolves(client):
    seen = set()
    queue = _html_seeds()
    broken = []
    pages = 0
    while queue:
        path = queue.pop(0)
        path = urldefrag(path)[0] or "/"
        if path in seen:
            continue
        seen.add(path)
        resp = _get(client, path)
        pages += 1
        assert resp.status_code == 200, f"{path} -> HTTP {resp.status_code}"
        ctype = resp.headers.get("content-type", "")
        body = resp.text
        if "html" not in ctype and "<html" not in body[:300].lower() and "<!doctype" not in body[:300].lower():
            continue
        parser = _Links()
        parser.feed(body)
        for raw in parser.refs:
            if raw.startswith(("mailto:", "tel:", "javascript:", "data:", "blob:", "#")):
                if raw.startswith("#") and raw[1:] and raw[1:] not in parser.ids:
                    broken.append((path, raw, "missing anchor"))
                continue
            full = urljoin("http://127.0.0.1" + path, raw)
            parsed = urlparse(full)
            if parsed.scheme in ("http", "https") and parsed.hostname not in ("127.0.0.1", "localhost"):
                continue
            target = parsed.path or "/"
            if parsed.query:
                target = target + "?" + parsed.query
            hit = _get(client, target)
            if hit.status_code != 200:
                broken.append((path, raw, hit.status_code))
                continue
            if parsed.fragment and "html" in hit.headers.get("content-type", ""):
                ids = set(re.findall(r'\bid=["\']([^"\']+)["\']', hit.text))
                if parsed.fragment not in ids:
                    broken.append((path, raw, "missing anchor"))
            dest_type = hit.headers.get("content-type", "")
            if ("html" in dest_type or target.endswith("/") or target.endswith(".html")) and target not in seen:
                queue.append(target)
    assert pages >= 30
    assert broken == [], broken


def test_chat_diagram_assets_are_served_offline(client):
    chat = _get(client, "/chat.html")
    assert chat.status_code == 200
    assert 'src="/chat-diagrams.js"' in chat.text
    assert 'src="/vendor/mermaid.min.js"' in chat.text
    diagrams = _get(client, "/chat-diagrams.js")
    mermaid = _get(client, "/vendor/mermaid.min.js")
    license_txt = _get(client, "/vendor/mermaid.LICENSE.txt")
    assert diagrams.status_code == 200
    assert mermaid.status_code == 200
    assert license_txt.status_code == 200
    assert "sanitizeSvg" in diagrams.text
    assert len(mermaid.content) > 1_000_000
    assert b"cdn.jsdelivr.net" not in mermaid.content
    assert b"unpkg.com" not in mermaid.content
    assert "MIT License" in license_txt.text


def test_legacy_pi_paths_do_not_404(client):
    for path in (
        "/california/cdc-make-water-safe-during-emergency.pdf",
        "/california/tsunami-how-to-survive-cgs.pdf",
        "/technical/",
        "/books/",
        "/books/index.json",
        "/quick-reference/lantern-ref-anaphylaxis.html",
        "/quick-reference/lantern-ref-dry-food-storage.html",
    ):
        resp = _get(client, path)
        assert resp.status_code == 200, path


def test_user_facing_pages_hide_pi_and_secret_markers(client):
    banned = re.compile(
        r"prepperdisk|prepper disk|tailscale|ts\.net|<tailnet>|10\.42\.0\.1|/california/[^\"']+\.pdf|Example County County",
        re.I,
    )
    for path in _html_seeds():
        resp = _get(client, path)
        if resp.status_code != 200:
            continue
        if "html" not in resp.headers.get("content-type", ""):
            continue
        hit = banned.search(resp.text)
        assert hit is None, f"{path} contains {hit.group(0)!r}"
