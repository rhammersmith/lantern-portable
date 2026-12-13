"""Pure checks shared by the Windows smoke test.

kiwix-serve 3.8.1 answers an unscoped ``/search?pattern=`` with HTTP 400
(``confusion-of-tongues``) when the library holds more than one language.
The synthetic test ZIM is stored as language ``=en``. The bundled lantern
packs are ``eng``. A search scoped to one book id is valid in both layouts.
``--searchLimit`` defaults to 0 (no cap); the failure is the language mix,
not a 10-book limit. The catalog's first page is 10 entries, so the test ZIM
can be missing from ``/catalog/v2/entries`` once the 12 packs are installed.
"""
import re
import urllib.parse

ASK_QUESTION = "How do I purify water?"


def _entries(catalog_body):
    text = catalog_body.decode("utf-8", "replace") if isinstance(catalog_body, (bytes, bytearray)) else str(catalog_body or "")
    return re.findall(r"<entry\b[^>]*>.*?</entry>", text, flags=re.S)


def _uuid(entry):
    m = re.search(r"<id>\s*urn:uuid:([0-9a-fA-F-]+)\s*</id>", entry)
    return m.group(1) if m else ""


def catalog_search_path(catalog_body):
    """Full-text search URL scoped to one book, preferring the synthetic test ZIM."""
    entries = _entries(catalog_body)
    chosen = ""
    for entry in entries:
        if "Test ZIM" in entry:
            chosen = _uuid(entry)
            if chosen:
                break
    if not chosen:
        for entry in entries:
            chosen = _uuid(entry)
            if chosen:
                break
    if not chosen:
        return "/library/search?pattern=the"
    return "/library/search?pattern=the&books.id=" + urllib.parse.quote(chosen)


def clip_prompt(text, limit=48000):
    """Keep the start and the end of a Grok user message.

    Bundled lantern packs add long library excerpts. The question is appended
    after them, so a prefix-only cut drops ``Question: ...`` from the assertion.
    """
    text = "" if text is None else str(text)
    if len(text) <= limit:
        return text
    mark = "\n…\n"
    keep = max(0, limit - len(mark))
    head = keep // 2
    return text[:head] + mark + text[-(keep - head):]


def grok_request_ok(captured, question=ASK_QUESTION):
    """True when the mocked Grok call carried the key, model, excerpts, and the question.

    Excerpts may come from the synthetic test ZIM or from a bundled lantern pack.
    Either is a successful retrieval.
    """
    captured = captured or {}
    user = str(captured.get("user") or "")
    return (captured.get("auth") == "Bearer test-key-not-real"
            and captured.get("model") == "grok-test"
            and str(captured.get("path") or "").endswith("/chat/completions")
            and "Library excerpts" in user
            and ("Question: " + question) in user)


def prompt_detail(captured):
    out = {}
    for k, v in (captured or {}).items():
        s = str(v)
        if k == "user" and len(s) > 180:
            s = s[:90] + " … " + s[-90:]
        else:
            s = s[:90]
        out[k] = s
    return out
