"""Lantern custom ZIM packs: ranking boost, scoped search, and off-topic rerank penalty.

Kiwix and the embedding server are never contacted.
"""
import json
import urllib.error
import urllib.request

import retrieve


def _hit(name, title, link="/x", book="", snippet=""):
    return {
        "src": "kiwix",
        "book": book or title,
        "name": name,
        "title": title,
        "link": link,
        "snippet": snippet if snippet != "" else title,
    }


def _silence(monkeypatch):
    monkeypatch.setattr(retrieve, "pdf_search", lambda kw, n=20: [])
    monkeypatch.setattr(retrieve, "EMBED_URL", "")
    monkeypatch.setattr(retrieve, "_LBODY", {})


def test_is_lantern_names_and_display_titles_including_ampersand():
    assert retrieve.is_lantern("lantern-canning_en")
    assert retrieve.is_lantern("lantern-radio_en", "Lantern Radio & Comms")
    assert retrieve.is_lantern("Lantern Radio & Comms")
    assert retrieve.is_lantern("unmapped-id", "Lantern Radio & Comms")
    assert retrieve.is_lantern("", book="Lantern Food Storage")
    assert not retrieve.is_lantern("mdwiki_en_all", "MDWiki")
    assert not retrieve.is_lantern("wikipedia_en_all", "Wikipedia")
    assert not retrieve.is_lantern("lantern", "A lantern manual")
    assert not retrieve.is_lantern("my-lantern-pack", "Radio handbook")
    assert not retrieve.is_lantern(None, None)


def test_library_xml_ampersand_titles_map_to_zim_names(tmp_path, monkeypatch):
    xml = tmp_path / "library.xml"
    xml.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
        <library>
          <book id="radio" name="lantern-radio_en" title="Lantern Radio &amp; Comms" language="eng"/>
          <book id="food" name="lantern-food_en" title="Lantern Food &#38; Storage" language="eng"/>
          <book id="wiki" name="wikipedia_en_all" title="Wikipedia" language="eng"/>
          <book id="es" name="lantern-es" title="Lantern Comida" language="spa"/>
        </library>
        """,
        encoding="utf-8",
    )
    monkeypatch.setattr(retrieve, "LIBRARY_XML", str(xml))
    books = retrieve._book_ids()
    assert books["radio"] == ("lantern-radio_en", "Lantern Radio & Comms", "eng")
    assert books["food"][1] == "Lantern Food & Storage"
    index = {t: n for n, t, _ in books.values()}
    assert index["Lantern Radio & Comms"] == "lantern-radio_en"
    # The escaped form is not a kiwix-serve title, so it must not be the only map key.
    assert "Lantern Radio &amp; Comms" not in index
    missed = index.get("Lantern Radio & Comms", "Lantern Radio & Comms")
    assert retrieve.is_lantern(missed)
    assert retrieve.is_lantern("Lantern Radio & Comms")
    ids = retrieve.lantern_ids(books)
    assert ids == ["radio", "food"]
    assert "es" not in ids
    assert "wiki" not in ids


def test_lantern_weight_is_two_and_other_packs_stay_put():
    assert retrieve.LANTERN_BOOST == 2.0
    assert retrieve.LANTERN_BOOK_CAP == 5
    assert retrieve.weight("lantern-canning_en", "Pressure Canning Green Beans") == 2.0
    assert retrieve.weight("Lantern Radio & Comms", "GMRS Power") == 2.0
    assert retrieve.weight("radio_en", "GMRS Power", book="Lantern Radio & Comms") == 2.0
    assert retrieve.weight("mdwiki_en_all", "Deep cut") == 1.5
    assert retrieve.weight("wikibooks", "Photosynthesis") == 0.8
    assert retrieve.weight("junk", "Category: Something") == 0.0


def test_filler_stripping_and_progressive_queries():
    canning = retrieve.lantern_queries(retrieve.keywords("how long do I pressure can green beans"))
    assert canning == [
        ["pressure", "green", "beans"],
        ["pressure", "green", "bean"],
        ["pressure", "green"],
        ["pressure"],
    ]
    assert all("long" not in q and "how" not in q and "can" not in q for q in canning)
    gmrs = retrieve.lantern_queries(retrieve.keywords("GMRS max power limits"))
    assert gmrs == [["gmrs", "power"]]
    assert retrieve.lantern_queries(["long", "maximum", "limits"]) == []
    with_llm = retrieve.lantern_queries(["gmrs", "power"], ["repeater"])
    assert with_llm[0] == ["gmrs", "power", "repeater"]


def test_scoped_search_finds_canning_page_and_title_gates_a_lone_word(monkeypatch):
    _silence(monkeypatch)
    books = {
        "can": ("lantern-canning_en", "Lantern Canning", "eng"),
        "wiki": ("wikipedia_en_all", "Wikipedia", "eng"),
    }
    monkeypatch.setattr(retrieve, "BOOKS", books)
    calls = []

    def kiwix_search(kw, n=20, only=None):
        calls.append({"kw": list(kw), "n": n, "only": list(only) if only else only})
        good = _hit("lantern-canning_en", "Pressure Canning Green Beans", "/can/beans", "Lantern Canning")
        bad = _hit("lantern-canning_en", "Air-Ground Task Force", "/can/air", "Lantern Canning")
        if not only:
            return []
        if len(kw) == 1:
            return [bad, good]
        if "pressure" in kw and ("beans" in kw or "bean" in kw or "green" in kw):
            return [good]
        return []

    monkeypatch.setattr(retrieve, "kiwix_search", kiwix_search)
    _kw, hits = retrieve.search("how long do I pressure can green beans", k=4, use_llm=False)
    assert hits and hits[0]["title"] == "Pressure Canning Green Beans"
    assert all(h["title"] != "Air-Ground Task Force" for h in hits)
    scoped = [c for c in calls if c["only"]]
    assert scoped
    assert all(c["only"] == ["can"] and c["n"] == 10 for c in scoped)
    assert all("long" not in c["kw"] and "max" not in c["kw"] for c in scoped)
    assert all(c["only"] is None or "wiki" not in c["only"] for c in calls)


def test_no_lantern_packs_makes_no_scoped_kiwix_call(monkeypatch):
    _silence(monkeypatch)
    assert retrieve.lantern_ids() == []
    calls = []

    def kiwix_search(kw, n=20, only=None):
        calls.append(only)
        if only:
            raise AssertionError("scoped Kiwix search with no Lantern packs installed")
        return []

    monkeypatch.setattr(retrieve, "kiwix_search", kiwix_search)
    assert retrieve.lantern_lists(["pressure", "beans"]) == []
    _kw, hits = retrieve.search("how long do I pressure can green beans", k=4, use_llm=False)
    assert hits == []
    assert calls
    assert all(only is None for only in calls)

    monkeypatch.setattr(retrieve, "BOOKS", {
        "can": ("lantern-canning_en", "Lantern Canning", "eng"),
    })
    assert retrieve.lantern_lists(["long", "maximum"]) == []
    assert all(only is None for only in calls)


def test_per_book_cap_is_five_for_lantern_and_three_otherwise(monkeypatch):
    _silence(monkeypatch)

    def search_named(name, book):
        def kiwix_search(kw, n=20, only=None):
            return [_hit(name, f"Chapter {i}", f"/{name}/{i}", book, snippet="note") for i in range(8)]

        monkeypatch.setattr(retrieve, "kiwix_search", kiwix_search)
        _kw, hits = retrieve.search("purple whirlwinds", k=8, use_llm=False)
        return hits

    lantern_hits = search_named("lantern-canning_en", "Lantern Canning")
    assert len(lantern_hits) == 5
    assert [h["title"] for h in lantern_hits] == [f"Chapter {i}" for i in range(5)]

    plain_hits = search_named("mdwiki_en_all", "MDWiki")
    assert len(plain_hits) == 3
    assert [h["title"] for h in plain_hits] == [f"Chapter {i}" for i in range(3)]


def test_display_title_gets_the_lantern_cap_when_the_name_map_misses(monkeypatch):
    _silence(monkeypatch)

    def kiwix_search(kw, n=20, only=None):
        return [_hit("Lantern Radio & Comms", f"Channel {i}", f"/r/{i}", "Lantern Radio & Comms") for i in range(6)]

    monkeypatch.setattr(retrieve, "kiwix_search", kiwix_search)
    _kw, hits = retrieve.search("purple whirlwinds", k=8, use_llm=False)
    assert len(hits) == 5
    assert retrieve.weight("Lantern Radio & Comms", "Channel 0") == 2.0


def _ranked_items():
    return [
        (1, _hit("lantern-military_en", "Air-Ground Task Force", "/l", "Lantern Military", snippet="...of a")),
        (1, _hit("wikibooks", "Photosynthesis", "/w", "Wikibooks", snippet="leaves")),
        (1, _hit("biology.", "Chlorophyll", "/b", "Biology", snippet="plants")),
        (1, _hit("earthscience.", "Rocks", "/e", "Earth science", snippet="minerals")),
    ]


def test_offtopic_lantern_hit_is_penalized_and_on_topic_lantern_is_not(monkeypatch):
    monkeypatch.setattr(retrieve, "EMBED_URL", "http://127.0.0.1:9/v1/embeddings")
    monkeypatch.setattr(retrieve, "_LBODY", {})
    monkeypatch.setattr(retrieve, "_lantern_body", lambda r: "convoy scheduling for an air-ground task force")

    def off_topic(texts):
        vecs = []
        for t in texts:
            low = t.lower()
            vecs.append([0.0, 1.0] if "air-ground" in low or "task force" in low else [1.0, 0.0])
        return vecs

    monkeypatch.setattr(retrieve, "_embed", off_topic)
    ranked = retrieve.semantic_rerank("photosynthesis", _ranked_items())
    titles = [r["title"] for _, r in ranked]
    assert titles[0] == "Photosynthesis"
    assert titles[-1] == "Air-Ground Task Force"

    def on_topic(texts):
        # The Lantern page is the best meaning match, so the boost must not be penalized away.
        vecs = []
        for i, _t in enumerate(texts):
            vecs.append([1.0, 0.0] if i in (0, 1) else [0.0, 1.0])
        return vecs

    monkeypatch.setattr(retrieve, "_embed", on_topic)
    kept = retrieve.semantic_rerank("what is an air-ground task force", _ranked_items())
    assert kept[0][1]["title"] == "Air-Ground Task Force"


def test_rerank_reads_article_start_from_the_kiwix_origin(monkeypatch):
    monkeypatch.setattr(retrieve, "EMBED_URL", "http://127.0.0.1:9/v1/embeddings")
    monkeypatch.setattr(retrieve, "KIWIX", "http://127.0.0.1:18099/library")
    monkeypatch.setattr(retrieve, "_LBODY", {})
    seen = {"urls": [], "docs": []}
    page = (
        "<html><script>secret()</script><style>.x{}</style>"
        "<body>Library › Pressure canning green beans takes ninety minutes at ten pounds.</body></html>"
    )

    class Resp:
        def read(self, n=-1):
            data = page.encode()
            return data if n < 0 else data[:n]

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    def fake_open(url, timeout=0):
        seen["urls"].append(url)
        return Resp()

    def fake_embed(texts):
        seen["docs"] = texts[1:]
        return [[1.0, 0.0] if i == 0 else [0.2, 0.0] for i in range(len(texts))]

    monkeypatch.setattr(urllib.request, "urlopen", fake_open)
    monkeypatch.setattr(retrieve, "_embed", fake_embed)
    items = _ranked_items()
    items[0][1]["link"] = "/content/lantern-canning/A/Beans"
    items[0][1]["snippet"] = "...of a"
    retrieve.semantic_rerank("how long do I pressure can green beans", items)
    assert seen["urls"] == ["http://127.0.0.1:18099/library/content/lantern-canning/A/Beans"]
    assert seen["docs"]
    blob = " ".join(seen["docs"])
    assert "ninety minutes" in blob
    assert "secret" not in blob
    assert "...of a" not in blob
    assert len(seen["docs"][0]) <= 500

    def broken_open(url, timeout=0):
        raise urllib.error.URLError("down")

    monkeypatch.setattr(retrieve, "_LBODY", {})
    monkeypatch.setattr(urllib.request, "urlopen", broken_open)
    items[0][1]["snippet"] = "<b>dial gauge</b>"
    items[0][1]["link"] = "/content/lantern-canning/A/Other"
    retrieve.semantic_rerank("pressure canning", items)
    assert "dial gauge" in " ".join(seen["docs"])
    assert "<b>" not in " ".join(seen["docs"])


def test_article_url_respects_library_root_and_absolute_links(monkeypatch):
    monkeypatch.setattr(retrieve, "KIWIX", "http://127.0.0.1:18099/library")
    assert retrieve._article_url("/content/lantern/A/Beans") == "http://127.0.0.1:18099/library/content/lantern/A/Beans"
    assert retrieve._article_url("/library/content/lantern/A/Beans") == "http://127.0.0.1:18099/library/content/lantern/A/Beans"
    assert retrieve._article_url("http://127.0.0.1:18099/library/content/x") == "http://127.0.0.1:18099/library/content/x"


def test_semantic_rerank_does_not_fetch_when_embeddings_are_off(monkeypatch):
    monkeypatch.setattr(retrieve, "EMBED_URL", "")

    def boom(*_a, **_k):
        raise AssertionError("article fetch without an embedding server")

    monkeypatch.setattr(retrieve, "_lantern_body", boom)
    monkeypatch.setattr(urllib.request, "urlopen", boom)
    items = _ranked_items()
    assert retrieve.semantic_rerank("photosynthesis", items) == items
    assert retrieve.LAST_SEM["used"] is False


def test_below_window_lantern_candidate_is_pulled_into_rerank(monkeypatch):
    _silence(monkeypatch)
    monkeypatch.setattr(retrieve, "EMBED_URL", "http://127.0.0.1:9/v1/embeddings")
    seen = {}

    def kiwix_search(kw, n=20, only=None):
        rows = [_hit("california", f"Shelf note {i}", f"/c/{i}", "California", snippet="note")
                for i in range(40)]
        rows.append(_hit("lantern-canning_en", "Pressure canning", "/z", "Lantern Canning", snippet="...of a"))
        return rows

    def fake_body(r):
        return "UNIQUE_LANTERN_BODY ninety minutes at ten pounds" if retrieve.is_lantern(r["name"], r.get("book", "")) else ""

    def fake_embed(texts):
        seen["docs"] = texts[1:]
        return [[1.0, 0.0] for _ in texts]

    monkeypatch.setattr(retrieve, "kiwix_search", kiwix_search)
    monkeypatch.setattr(retrieve, "_lantern_body", fake_body)
    monkeypatch.setattr(retrieve, "_embed", fake_embed)
    retrieve.search("purple whirlwinds", k=4, use_llm=False)
    assert len(seen["docs"]) == retrieve.SEM_N + 1
    assert any("UNIQUE_LANTERN_BODY" in doc for doc in seen["docs"])


def test_general_queries_do_not_keep_an_offtopic_lantern_hit_on_top(monkeypatch):
    _silence(monkeypatch)
    topics = ("photosynthesis", "Abraham Lincoln", "earthquakes")

    def kiwix_search(kw, n=20, only=None):
        topic = " ".join(kw)
        # The loose Lantern chapter is what Kiwix returned first. Four on-topic pages follow.
        rows = [_hit("lantern-military_en", "Air-Ground Task Force", "/l", "Lantern Military", snippet="convoy schedule")]
        for i in range(4):
            rows.append(_hit("wikibooks", f"{topic} notes {i}", f"/w/{i}", "Wikibooks", snippet=topic))
        return rows

    monkeypatch.setattr(retrieve, "kiwix_search", kiwix_search)

    for topic in topics:
        monkeypatch.setattr(retrieve, "EMBED_URL", "")
        _kw, keyword_hits = retrieve.search(topic, k=5, use_llm=False)
        assert keyword_hits[0]["name"] == "lantern-military_en"

        monkeypatch.setattr(retrieve, "EMBED_URL", "http://127.0.0.1:9/v1/embeddings")
        monkeypatch.setattr(retrieve, "_lantern_body", lambda r: "convoy scheduling for an air-ground task force")

        def fake_embed(texts, topic=topic):
            vecs = []
            for t in texts:
                low = t.lower()
                if "air-ground" in low or "task force" in low or "convoy" in low:
                    vecs.append([0.0, 1.0])
                else:
                    vecs.append([1.0, 0.0])
            return vecs

        monkeypatch.setattr(retrieve, "_embed", fake_embed)
        _kw, hits = retrieve.search(topic, k=5, use_llm=False)
        assert hits[0]["name"] == "wikibooks"
        assert topic.lower() in hits[0]["title"].lower()
        assert hits[0]["title"] != "Air-Ground Task Force"


def test_retrieve_source_has_no_fixed_article_host_or_prepper_branding():
    from pathlib import Path
    text = Path(retrieve.__file__).read_text(encoding="utf-8")
    assert 'urlopen("http://127.0.0.1:8099"' not in text
    assert "prepperdisk" not in text.lower()
    assert "Prepper Disk" not in text
    # The library default may still name the historical data directory; the boost must not add a new one.
    assert text.count("/srv/prepper") == 2
