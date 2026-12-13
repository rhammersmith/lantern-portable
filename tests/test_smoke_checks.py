"""Smoke-test helpers for a library that may or may not include the bundled lantern packs."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import smoke_checks


def _entry(uuid, title, name, lang):
    return (
        "<entry>"
        f"<id>urn:uuid:{uuid}</id>"
        f"<title>{title}</title>"
        f"<name>{name}</name>"
        f"<language>{lang}</language>"
        "</entry>"
    )


def _catalog(entries):
    body = "<?xml version='1.0'?><feed>" + "".join(entries) + "</feed>"
    return body.encode()


def test_search_scopes_to_the_test_zim_when_it_is_the_only_book():
    uuid = "eeb924bb-0f5b-60f6-9d13-1259f6516ae7"
    body = _catalog([_entry(uuid, "=Test ZIM file", "", "=en")])
    assert smoke_checks.catalog_search_path(body) == "/library/search?pattern=the&books.id=" + uuid


def test_search_scopes_to_the_test_zim_when_bundled_packs_fill_the_first_page():
    packs = [
        _entry(f"00000000-0000-4000-8000-{i:012d}", f"Lantern pack {i}", f"lantern-pack-{i}", "eng")
        for i in range(12)
    ]
    test_uuid = "eeb924bb-0f5b-60f6-9d13-1259f6516ae7"
    body = _catalog(packs + [_entry(test_uuid, "=Test ZIM file", "", "=en")])
    path = smoke_checks.catalog_search_path(body)
    assert path.endswith(test_uuid)
    assert "books.id=" in path
    assert "pattern=the&books.name" not in path


def test_search_stays_scoped_when_only_lantern_packs_are_listed():
    uuid = "0b341916-eb4d-3baa-f2d3-0e85d98d0a69"
    body = _catalog([_entry(uuid, "Lantern Water &amp; Sanitation", "lantern-wash", "eng")])
    assert "books.id=" + uuid in smoke_checks.catalog_search_path(body)


def test_grok_check_passes_for_the_synthetic_zim_and_for_a_long_lantern_excerpt():
    short = {
        "path": "/v1/chat/completions",
        "auth": "Bearer test-key-not-real",
        "model": "grok-test",
        "user": "Library excerpts:\n\n[1] Test ZIM file:\nfile test zim\n\nQuestion: How do I purify water?\n",
    }
    assert smoke_checks.grok_request_ok(short)

    wash = (
        "Library excerpts:\n\n[1] CDC/EPA emergency water disinfection (bleach) (QUICK REFERENCE):\n"
        + ("Boil water. " * 5000)
        + "\n\n[2] Emergency disinfection (lantern-wash):\n"
        + "\n\nQuestion: How do I purify water?\n\nAnswer in English."
    )
    assert len(wash) > 48000
    assert "Question: How do I purify water?" not in wash[:4000]
    captured = {
        "path": "/v1/chat/completions",
        "auth": "Bearer test-key-not-real",
        "model": "grok-test",
        "user": smoke_checks.clip_prompt(wash),
    }
    assert smoke_checks.grok_request_ok(captured)
    assert "CDC/EPA emergency water disinfection" in captured["user"]
    assert "Test ZIM" not in captured["user"]


def test_grok_check_rejects_a_prompt_that_lost_the_question():
    captured = {
        "path": "/v1/chat/completions",
        "auth": "Bearer test-key-not-real",
        "model": "grok-test",
        "user": "Library excerpts:\n\n[1] CDC/EPA emergency water disinfection ",
    }
    assert not smoke_checks.grok_request_ok(captured)
    assert not smoke_checks.grok_request_ok(dict(captured, model="other"))
    assert not smoke_checks.grok_request_ok(dict(captured, auth="Bearer wrong", user=captured["user"] + "\nQuestion: How do I purify water?"))
