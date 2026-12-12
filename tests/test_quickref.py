"""Quick-reference cards that lead an Ask answer. No model and no library server."""
import app


def titles(question):
    return [s["title"] for s in app._leading_sources(question)]


def test_bowline_card_is_the_exclusive_source():
    lead = app._leading_sources("how do I tie a bowline")
    assert lead[0]["book"] == "Quick reference"
    assert lead[0]["exclusive"] is True
    assert "rabbit" in lead[0]["excerpt"]


def test_anaphylaxis_card():
    lead = app._leading_sources("throat swelling after a bee sting")
    assert any("anaphylaxis" in t.lower() or "allergic" in t.lower() for t in titles("throat swelling after a bee sting"))
    card = next(s for s in lead if s["book"] == "Quick reference" and "epinephrine" in s["excerpt"].lower())
    assert "911" in card["excerpt"]


def test_rice_shelf_life_card():
    lead = app._leading_sources("how long does rice last in the pantry")
    card = next(s for s in lead if "FoodKeeper" in s["title"] or "rice" in s["title"].lower())
    assert card["book"] == "Quick reference"
    assert "white" in card["excerpt"].lower()
    assert "2 years" in card["excerpt"]


def test_bleach_water_card():
    lead = app._leading_sources("how do I purify drinking water with bleach")
    assert lead[0]["book"] == "Quick reference"
    assert "boil" in lead[0]["excerpt"].lower()


def test_unrelated_question_has_no_card():
    assert app._leading_sources("what is the capital of france") == []
