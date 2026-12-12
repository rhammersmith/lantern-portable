"""Chat uploads, retention, and the send endpoint. The model server is not running."""
import asyncio
import io
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from portable import chat, research


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("LANTERN_CHAT_DIR", str(tmp_path))
    app = FastAPI()
    g = {
        "LLM": "http://127.0.0.1:9",
        "POOL": ThreadPoolExecutor(2),
        "sse": lambda obj: f"data: {json.dumps(obj)}\n\n",
        "gather": lambda question, extra=None, k=3: ([], [], []),
        "_leading_sources": lambda question: [],
        "OLD_TQ": __import__("re").compile(r"(?!x)x"),
        "prepare_photo": lambda data, size=768: "data:image/jpeg;base64,xx",
        "_lock": asyncio.Lock(),
        "_queue_join": lambda kind: 1,
        "_queue_position": lambda tid: 1,
        "_queue_leave": lambda tid: None,
        "_queue_start": lambda tid, kind: None,
        "_queue_finish": lambda kind, seconds: None,
        "_job_kind": None,
        "ai_label": lambda: "Gemma 4 E4B",
        "retrieve": research_retrieve(),
        "_kiwix_text": lambda link: "",
        "_pdf_text": lambda row: "",
        "_excerpt": lambda text, words, **kw: text[:200],
        "nice_book": lambda name: name,
    }
    # The finish path reads the live job kind off the same dict the Ask app uses.
    def start(tid, kind):
        g["_job_kind"] = kind

    def finish(kind, seconds):
        if g.get("_job_kind") == kind:
            g["_job_kind"] = None

    g["_queue_start"] = start
    g["_queue_finish"] = finish
    chat.install(app, g)
    with TestClient(app) as c:
        yield c


def research_retrieve():
    class R:
        @staticmethod
        def keywords(q):
            return ["water"]

        @staticmethod
        def search(q, k=8, use_llm=True):
            return ["water"], []

        @staticmethod
        def canon_title_dedupe(title):
            return title

    return R


def test_upload_text_pdf_docx_and_photo(client, tmp_path):
    r = client.post("/api/chat/upload", files={"file": ("notes.txt", b"Hello from a text file", "text/plain")})
    assert r.status_code == 200
    body = r.json()
    assert body["kind"] == "text" and body["chars"] > 0
    saved = Path(tmp_path, body["id"], "notes.txt").read_bytes()
    assert saved == b"Hello from a text file"
    down = client.get(f"/api/chat/file/{body['id']}/notes.txt")
    assert down.status_code == 200
    assert down.headers["content-type"].startswith("application/octet-stream")
    assert down.content == b"Hello from a text file"

    pdf = b"%PDF-1.1\nBT (Hello from PDF) Tj ET\n"
    r = client.post("/api/chat/upload", files={"file": ("page.pdf", pdf, "application/pdf")})
    assert r.status_code == 200 and r.json()["kind"] == "pdf"
    assert "Hello from PDF" in Path(tmp_path, r.json()["id"], "text.txt").read_text(encoding="utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", "<w:document><w:p><w:t>Hello docx</w:t></w:p></w:document>")
    r = client.post("/api/chat/upload", files={"file": ("page.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    assert r.status_code == 200 and r.json()["kind"] == "document"
    assert "Hello docx" in Path(tmp_path, r.json()["id"], "text.txt").read_text(encoding="utf-8")

    r = client.post("/api/chat/upload", files={"file": ("shot.png", b"\x89PNG not really", "image/png")})
    assert r.status_code == 200 and r.json()["kind"] == "image"
    assert Path(tmp_path, r.json()["id"], "image.txt").read_text(encoding="utf-8").startswith("data:image/jpeg")


def test_upload_rejects_empty_oversize_and_path_traversal(client, tmp_path, monkeypatch):
    assert client.post("/api/chat/upload", files={"file": ("empty.txt", b"", "text/plain")}).status_code == 400
    monkeypatch.setattr(chat, "MAX_FILE", 8)
    r = client.post("/api/chat/upload", files={"file": ("big.txt", b"0123456789", "text/plain")})
    assert r.status_code == 413
    monkeypatch.setattr(chat, "MAX_FILE", 20 * 1024 * 1024)
    r = client.post("/api/chat/upload", files={"file": ("../../secret.txt", b"hidden", "text/plain")})
    assert r.status_code == 200
    assert r.json()["name"] == "secret.txt"
    assert Path(tmp_path, r.json()["id"], "secret.txt").is_file()
    assert ".." not in r.json()["id"]
    assert client.get("/api/chat/file/not-a-real-id/secret.txt").status_code == 404


def test_cleanup_drops_old_uploads(tmp_path, monkeypatch):
    monkeypatch.setenv("LANTERN_CHAT_DIR", str(tmp_path))
    old = tmp_path / "olddirabc"
    old.mkdir()
    (old / "a.txt").write_text("x", encoding="utf-8")
    keep = tmp_path / "newdirabc"
    keep.mkdir()
    (keep / "b.txt").write_text("y", encoding="utf-8")
    old_time = chat._now() - (chat.KEEP_DAYS + 1) * 86400
    os_utime(old, old_time)
    chat._cleanup()
    assert not old.exists()
    assert keep.exists()


def os_utime(path, when):
    import os
    os.utime(path, (when, when))


def test_build_messages_keeps_the_newest_turns_and_the_photo(tmp_path, monkeypatch):
    monkeypatch.setenv("LANTERN_CHAT_DIR", str(tmp_path))
    fid = "abcdefghijklmnop"
    d = tmp_path / fid
    d.mkdir()
    (d / "image.txt").write_text("data:image/jpeg;base64,abc", encoding="utf-8")
    (d / "meta.json").write_text(json.dumps({"id": fid, "name": "p.jpg", "size": 10, "kind": "image", "chars": 0}), encoding="utf-8")
    history = [{"role": "user", "content": "old " * 800, "files": []},
               {"role": "assistant", "content": "old answer " * 800, "files": []},
               {"role": "user", "content": "what is this?", "files": [fid]}]
    msgs, dropped = chat.build_messages(history, [{"n": 1, "title": "Card", "excerpt": "Boil water."}])
    assert dropped >= 1
    assert msgs[0]["role"] == "system"
    last = msgs[-1]
    assert last["role"] == "user"
    assert any(part.get("type") == "image_url" for part in last["content"])
    text = " ".join(part.get("text", "") for part in last["content"])
    assert "Boil water." in text


def test_send_validates_and_does_not_need_a_sandbox(client):
    assert client.post("/api/chat/send", json={"messages": []}).status_code == 400
    assert client.post("/api/chat/send", content=b"not-json", headers={"content-type": "application/json"}).status_code == 400
    r = client.post("/api/chat/send", json={"code": True, "research": True, "messages": [{"role": "user", "content": "How do I store rice?"}]})
    assert r.status_code == 200
    assert "Research needs the offline AI" in r.text
    assert "bwrap" not in r.text.lower()
    assert "error" in r.text


def test_research_talks_to_the_local_model_only(monkeypatch):
    seen = {}

    class Body(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    def fake_open(req, timeout=0):
        seen["url"] = req.full_url
        seen["body"] = json.loads(req.data.decode())
        payload = {"choices": [{"message": {"role": "assistant", "content": "done"}}]}
        return Body(json.dumps(payload).encode())

    monkeypatch.setattr(research.urllib.request, "urlopen", fake_open)
    assert research.local_up("") is False
    g = {"LLM": "http://127.0.0.1:9", "retrieve": research_retrieve(), "_kiwix_text": lambda link: "",
         "_pdf_text": lambda row: "", "_excerpt": lambda *a, **k: "", "nice_book": lambda name: name}
    sources, steps = research.run("how do I store rice", "", g)
    assert sources == []
    assert seen["url"] == "http://127.0.0.1:9/v1/chat/completions"
    assert "8081" not in seen["url"]
    assert "gptoss" not in json.dumps(seen["body"])
    assert seen["body"]["tools"]


def test_pages_omit_the_sandbox():
    root = Path(__file__).resolve().parents[1]
    html = (root / "portable" / "web" / "chat.html").read_text(encoding="utf-8")
    index = (root / "portable" / "web" / "index.html").read_text(encoding="utf-8")
    chat_py = (root / "portable" / "chat.py").read_text(encoding="utf-8")
    research_py = (root / "portable" / "research.py").read_text(encoding="utf-8")
    blob = "\n".join((html, chat_py, research_py))
    assert 'href="/chat.html"' in index
    assert "Research" in html and "/api/chat/upload" in html
    for banned in ("bwrap", "coderun", "prepperdisk", "/srv/prepper", "Run code"):
        assert banned not in blob
