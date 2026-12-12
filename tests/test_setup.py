"""First-run guide: empty drive, RAM recommendation, skip, and the starter download."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from portable import setup
from portable.models import GB, LIGHT_RAM_BYTES, STRONG_RAM_BYTES

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "portable" / "web"


def snap(models, zims, ram, free=40 * GB, guard=3 * GB, fs="exFAT", settings=None):
    return setup.snapshot(str(models), str(zims), ram, free, guard, fs, settings or {})


def test_empty_drive_needs_the_guide_and_a_file_ends_it(tmp_path):
    models, zims = tmp_path / "models", tmp_path / "zims"
    models.mkdir(); zims.mkdir()
    empty = snap(models, zims, 16 * GB)
    assert empty["show"] is True
    assert empty["has_model"] is False
    assert empty["has_library"] is False
    assert empty["skipped"] is False

    (models / "empty.gguf").write_bytes(b"")
    (zims / "empty.zim").write_bytes(b"")
    still = snap(models, zims, 16 * GB)
    assert still["show"] is True
    assert still["has_model"] is False
    assert still["has_library"] is False

    (models / "gemma-3-1b-it-Q4_K_M.gguf").write_bytes(b"gguf")
    with_model = snap(models, zims, 4 * GB)
    assert with_model["show"] is False
    assert with_model["has_model"] is True
    assert with_model["can_reopen"] is False

    (zims / "water.zim").write_bytes(b"zim")
    (models / "gemma-3-1b-it-Q4_K_M.gguf").unlink()
    with_book = snap(models, zims, 16 * GB)
    assert with_book["show"] is False
    assert with_book["has_library"] is True

    missing = snap(tmp_path / "no-models", tmp_path / "no-zims", 0)
    assert missing["show"] is True
    assert missing["ram_tier"] == "unknown"


def test_recommendation_follows_the_three_ram_tiers(tmp_path):
    models, zims = tmp_path / "models", tmp_path / "zims"
    models.mkdir(); zims.mkdir()
    low = snap(models, zims, 4 * GB)
    mid = snap(models, zims, LIGHT_RAM_BYTES)
    high = snap(models, zims, STRONG_RAM_BYTES)
    just_under = snap(models, zims, LIGHT_RAM_BYTES - 1)
    just_under_strong = snap(models, zims, STRONG_RAM_BYTES - 1)

    assert low["ram_tier"] == "light"
    assert just_under["ram_tier"] == "light"
    assert mid["ram_tier"] == "mid"
    assert just_under_strong["ram_tier"] == "mid"
    assert high["ram_tier"] == "strong"

    assert low["recommended_addon"]["id"] == "ai-gemma3-1b"
    assert mid["recommended_addon"]["id"] == "ai-gemma4-e4b"
    assert high["recommended_addon"]["id"] == "ai-gemma4-e4b"
    assert "Gemma 3 1B" in low["explain"]
    assert "6.5" in low["explain"]
    assert "crawl" in low["explain"]
    assert "Gemma 4 E4B" in mid["explain"]
    assert "26B" in high["explain"]
    assert "Gemma 4 E4B" in high["explain"]
    names = [z["name"] for z in low["core_zims"]]
    assert names == [
        "zimgit-post-disaster_en",
        "zimgit-medicine_en",
        "zimgit-water_en",
        "zimgit-food-preparation_en",
        "ready.gov_en_all",
    ]
    assert low["recommended_addon"]["fits"] is True
    assert low["recommended_addon"]["size_hint"] == 806058272
    assert "exFAT" in low["disk_explain"]
    # Downloads and Status show decimal GB (bytes / 1e9). 264301453312 is 264.3 GB, not 246 GiB.
    disk = setup.explain_disk(264301453312, 3 * GB, "ext4")
    assert "264.3 GB free" in disk
    assert "keeps 3 GB free" in disk
    assert "246" not in disk

    tight = snap(models, zims, 4 * GB, free=GB, guard=3 * GB)
    assert tight["recommended_addon"]["fits"] is False
    assert tight["space_note"]
    assert tight["show"] is True


def test_skip_and_reopen_round_trip(tmp_path):
    models, zims = tmp_path / "models", tmp_path / "zims"
    models.mkdir(); zims.mkdir()
    state = {"setup_skipped": False}

    def current():
        return snap(models, zims, 4 * GB, settings=state)

    app = FastAPI()
    setup.install_routes(app, current, lambda skipped: state.__setitem__("setup_skipped", bool(skipped)),
                         lambda addon_id, zims_: {"queued": [], "errors": []})
    with TestClient(app) as client:
        first = client.get("/api/portable/setup")
        assert first.status_code == 200
        body = first.json()
        assert body["show"] is True
        assert body["ram_tier"] == "light"
        assert body["recommended_addon"]["id"] == "ai-gemma3-1b"
        assert "about 4 GB" in body["explain"]

        skipped = client.post("/api/portable/setup/skip", json={})
        assert skipped.status_code == 200
        hidden = skipped.json()
        assert hidden["show"] is False
        assert hidden["skipped"] is True
        assert hidden["can_reopen"] is True
        assert state["setup_skipped"] is True
        assert client.get("/api/portable/setup").json()["show"] is False

        opened = client.post("/api/portable/setup/skip", json={"skipped": False})
        assert opened.json()["show"] is True
        assert opened.json()["skipped"] is False

        (zims / "ready.zim").write_bytes(b"zim")
        done = client.get("/api/portable/setup").json()
        assert done["show"] is False
        assert done["has_library"] is True
        assert done["can_reopen"] is False


def test_starter_download_queues_the_model_and_one_flavour(tmp_path):
    calls = []

    class Job:
        def __init__(self, title):
            self.title = title

        def public(self):
            return {"title": self.title, "state": "queued"}

    class DL:
        def add_addon(self, aid):
            calls.append(("addon", aid))
            return Job(aid)

        def add_zim(self, meta4, title):
            calls.append(("zim", meta4, title))
            return Job(title)

    def catalog(name):
        return {"items": [
            {"name": name, "title": name + " maxi", "flavour": "maxi", "size": 5000,
             "meta4": f"https://download.kiwix.org/{name}_maxi.zim.meta4"},
            {"name": name, "title": name + " nopic", "flavour": "nopic", "size": 800,
             "meta4": f"https://download.kiwix.org/{name}_nopic.zim.meta4"},
        ]}

    app = FastAPI()

    def start(addon_id, zim_names):
        return setup.queue_starter(DL(), addon_id, zim_names, catalog)

    setup.install_routes(app, lambda: {}, lambda skipped: None, start)
    with TestClient(app) as client:
        bad = client.post("/api/portable/setup/start", json={"addon_id": "", "zims": []})
        assert bad.status_code == 400
        unknown = client.post("/api/portable/setup/start", json={"zims": ["wikipedia_en_all"]})
        assert unknown.status_code == 400
        pack = client.post("/api/portable/setup/start", json={"addon_id": "routes-california", "zims": []})
        assert pack.status_code == 400

        ok = client.post("/api/portable/setup/start", json={
            "addon_id": "ai-gemma3-1b",
            "zims": ["zimgit-water_en", "ready.gov_en_all"],
        })
        assert ok.status_code == 200
        body = ok.json()
        assert body["errors"] == []
        assert [q["title"] for q in body["queued"]] == ["ai-gemma3-1b", "zimgit-water_en nopic", "ready.gov_en_all nopic"]
        assert calls[0] == ("addon", "ai-gemma3-1b")
        assert calls[1][1].endswith("zimgit-water_en_nopic.zim.meta4")
        assert "maxi" not in calls[1][1]

        offline = client.post("/api/portable/setup/start", json={
            "addon_id": "ai-gemma4-e4b",
            "zims": ["zimgit-water_en"],
        })

    def down(name):
        raise OSError("offline")

    result = setup.queue_starter(DL(), "ai-gemma4-e4b", ["zimgit-water_en"], down)
    assert result["queued"][0]["title"] == "ai-gemma4-e4b"
    assert result["errors"][0]["name"] == "zimgit-water_en"
    assert "catalog" in result["errors"][0]["error"]
    assert offline.status_code == 200


def test_home_page_offers_skip_progress_and_the_normal_home():
    index = (WEB / "index.html").read_text(encoding="utf-8")
    script = (WEB / "setup.js").read_text(encoding="utf-8")
    assert 'id="setup"' in index
    assert "Skip / I'm offline" in index
    assert 'href="/downloads.html"' in index
    assert 'src="/setup.js"' in index
    assert 'class="card hidden" id="setup"' in index
    assert 'class="grid"' in index
    assert 'href="/ask.html"' in index
    assert "/api/portable/setup/skip" in script
    assert "/api/portable/setup/start" in script
    assert "/api/dl/jobs" in script
    assert "skipped: false" in script
    assert "if (!plan.show)" in script
    assert "classList.add('hidden')" in script
    assert "data-addon" in script
    assert "data-zim" in script
    import portable.gateway
    assert portable.gateway.Gateway
