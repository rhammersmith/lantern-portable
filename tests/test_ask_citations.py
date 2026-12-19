"""Ask quick-reference citations point at local pages, not back at Ask."""
import app


DEAD_PREFIXES = ("/california/", "/books/", "/technical/")


def _links(question):
    return [s["link"] for s in app._leading_sources(question)]


def test_bleach_card_does_not_link_to_ask():
    lead = app._leading_sources("how do I purify drinking water with bleach")
    card = next(s for s in lead if s["title"].startswith("CDC/EPA"))
    assert card["link"] != "/ask.html"
    assert card["link"] == "/guides/water.html"


def test_quick_reference_links_are_local_pages():
    questions = [
        "how do I purify creek water?",
        "what to do during a tsunami",
        "poison oak rash",
        "someone was stung by a bee and their throat is swelling",
        "how long does rice last in the pantry",
        "severe bleeding from a cut",
    ]
    for question in questions:
        for link in _links(question):
            assert link != "/ask.html", question
            assert not link.endswith(".pdf"), (question, link)
            if link.startswith("/california/"):
                assert link in ("/california/", "/california"), (question, link)
            for prefix in DEAD_PREFIXES:
                if prefix == "/california/":
                    continue
                assert not link.startswith(prefix), (question, link)


def test_ask_page_renders_safe_source_links():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "upstream" / "web" / "ask.html").read_text(encoding="utf-8")
    assert "function srcLink(" in text
    assert "href === '/ask.html'" in text
