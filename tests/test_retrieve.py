"""Topic shelves and the embedding fallback. Kiwix and the embedding server are never contacted."""
import json
import urllib.request

import retrieve


def _hit(name, title, link="/x"):
    return {"src": "kiwix", "book": title, "name": name, "title": title, "link": link, "snippet": title}


def _patch_search(monkeypatch):
    calls = []

    def kiwix_in(prefixes, kw, n=10):
        calls.append((tuple(prefixes), list(kw)))
        title = " ".join(kw) or "hit"
        return [_hit(prefixes[0], title, link="/" + prefixes[0])]

    def kiwix_search(kw, n=20, only=None):
        return []

    def pdf_search(kw, n=20):
        return []

    monkeypatch.setattr(retrieve, "kiwix_in", kiwix_in)
    monkeypatch.setattr(retrieve, "kiwix_search", kiwix_search)
    monkeypatch.setattr(retrieve, "pdf_search", pdf_search)
    monkeypatch.setattr(retrieve, "EMBED_URL", "")
    return calls


def test_fiction_shelf_is_left_out_of_general_search():
    eng, other = retrieve.classify_ids(retrieve._book_ids())
    assert "med" in eng and "craft" in eng
    assert "fic" not in eng and "fic" not in other
    assert "es" in other


def test_make_question_searches_the_make_shelf(monkeypatch):
    calls = _patch_search(monkeypatch)

    def boom(*_a, **_k):
        raise AssertionError("embedding endpoint should not be called")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    kw, hits = retrieve.search("How do I build a log cabin by hand?", k=5, use_llm=False)
    prefixes = {p for prefs, _kw in calls for p in prefs}
    assert "gutenberg_en_lcc-t" in prefixes
    assert "crafts." in prefixes
    assert hits
    assert "cabin" in kw or "build" in kw


def test_latrine_question_searches_the_sanitation_shelf(monkeypatch):
    calls = _patch_search(monkeypatch)
    retrieve.search("How do I build a latrine?", k=4, use_llm=False)
    prefixes = {p for prefs, _kw in calls for p in prefs}
    assert "zimgit-water" in prefixes
    assert "appropedia" in prefixes


def test_medical_question_searches_the_medical_shelf(monkeypatch):
    calls = _patch_search(monkeypatch)
    retrieve.search("How do I treat a deep cut?", k=4, use_llm=False)
    prefixes = {p for prefs, _kw in calls for p in prefs}
    assert "mdwiki" in prefixes
    assert "zimgit-medicine" in prefixes


def test_poison_question_is_medical_and_routed(monkeypatch):
    calls = _patch_search(monkeypatch)
    assert retrieve.is_medical("my child drank bleach")
    retrieve.search("my child drank bleach", k=4, use_llm=False)
    queries = [" ".join(kw) for _prefs, kw in calls]
    assert any("poison" in q for q in queries)


def test_semantic_rerank_is_instant_when_no_embed_url(monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("no embedding request when EMBED_URL is empty")

    monkeypatch.setattr(retrieve, "EMBED_URL", "")
    monkeypatch.setattr(urllib.request, "urlopen", boom)
    items = [(1.0 / (i + 1), _hit("mdwiki", f"Hit {i}")) for i in range(6)]
    assert retrieve.semantic_rerank("how do I treat a cut", items) == items
    assert retrieve.LAST_SEM["used"] is False


def test_semantic_rerank_fuses_meaning_and_falls_back_on_error(monkeypatch):
    items = [(1, _hit("a", "zero")), (1, _hit("b", "one")), (1, _hit("c", "two")), (1, _hit("d", "three"))]

    def fake_embed(texts):
        # Query plus docs. Make the second document the best match.
        q = [1.0, 0.0]
        docs = [[0.0, 1.0], [1.0, 0.0], [0.2, 0.0], [0.0, 0.2]]
        return [q] + docs

    monkeypatch.setattr(retrieve, "EMBED_URL", "http://127.0.0.1:9/v1/embeddings")
    monkeypatch.setattr(retrieve, "_embed", fake_embed)
    ranked = retrieve.semantic_rerank("question", items)
    assert ranked[0][1]["title"] == "one"
    assert retrieve.LAST_SEM["used"] is True

    def broken(texts):
        raise TimeoutError("down")

    monkeypatch.setattr(retrieve, "_embed", broken)
    again = retrieve.semantic_rerank("question", items)
    assert [r["title"] for _, r in again] == ["zero", "one", "two", "three"]
    assert retrieve.LAST_SEM["error"] == "TimeoutError"


def test_embed_request_uses_the_configured_url(monkeypatch):
    import io
    seen = {}

    class Body(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    def fake_open(req, timeout=0):
        seen["url"] = req.full_url
        seen["body"] = json.loads(req.data.decode())
        return Body(json.dumps({"data": [{"index": 0, "embedding": [3.0, 4.0]}]}).encode())

    monkeypatch.setattr(retrieve, "EMBED_URL", "http://127.0.0.1:9/v1/embeddings")
    monkeypatch.setattr(retrieve, "EMBED_MODEL", "embed")
    monkeypatch.setattr(urllib.request, "urlopen", fake_open)
    vecs = retrieve._embed(["hello"])
    assert seen["url"] == "http://127.0.0.1:9/v1/embeddings"
    assert seen["body"]["model"] == "embed"
    assert abs(vecs[0][0] - 0.6) < 1e-9
