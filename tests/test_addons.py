"""Optional model add-ons: catalog entries and the free-space check before a download starts."""
import json
from pathlib import Path

import pytest

from portable import downloader
from portable.models import GB, LIGHT_RAM_BYTES, STRONG_RAM_BYTES, discover, select_ai

ROOT = Path(__file__).resolve().parents[1]


def catalog():
    return json.loads((ROOT / "addons.json").read_text(encoding="utf-8"))


def by_id():
    return {a["id"]: a for a in catalog()["addons"]}


def test_26b_and_embedding_addons_are_pinned_and_sized():
    addons = by_id()
    big = addons["ai-gemma4-26b"]
    assert big["install"] == "ai"
    assert "32 GB" in big["summary"]
    assert big["size_hint"] == sum(f["size"] for f in big["files"])
    assert big["size_hint"] > 17 * 10**9
    dests = {Path(f["dest"]).name: f for f in big["files"]}
    model = dests["gemma-4-26B-A4B-it-UD-Q4_K_XL.gguf"]
    mm = dests["gemma-4-26B-A4B-it-mmproj-F16.gguf"]
    assert model["size"] == 17010980576
    assert mm["size"] == 1193058784
    for f in big["files"]:
        assert f["url"].startswith("https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF/resolve/c099eb48e663fd284577b04978a94ffccb261841/")
        assert len(f["sha256"]) == 64
        assert ".." not in f["dest"]

    emb = addons["ai-qwen3-embedding-0.6b"]
    assert emb["install"] == "embed"
    assert emb["size_hint"] == 639150592
    f = emb["files"][0]
    assert f["dest"] == "models/Qwen3-Embedding-0.6B-Q8_0.gguf"
    assert f["url"].startswith("https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF/resolve/370f27d7550e0def9b39c1f16d3fbaa13aa67728/")
    assert len(f["sha256"]) == 64
    assert "keyword" in emb["summary"]


def test_lightweight_addon_is_pinned_to_the_public_gguf():
    light = by_id()["ai-gemma3-1b"]
    assert light["install"] == "ai"
    assert light["size_hint"] == sum(f["size"] for f in light["files"])
    assert "6.5" in light["summary"]
    f = light["files"][0]
    assert f["dest"] == "models/gemma-3-1b-it-Q4_K_M.gguf"
    assert f["size"] == 806058272
    assert f["sha256"] == "8270790f3ab69fdfe860b7b64008d9a19986d8df7e407bb018184caa08798ebd"
    assert f["url"] == ("https://huggingface.co/unsloth/gemma-3-1b-it-GGUF/resolve/"
                        "f0b45be0aac41bd6a100a4b5734cad5f67255bfb/gemma-3-1b-it-Q4_K_M.gguf")
    assert ".." not in f["dest"]
    assert light["size_hint"] < 1 * 10**9


def test_lightweight_addon_name_is_what_a_4gb_pc_loads(tmp_path):
    light = by_id()["ai-gemma3-1b"]
    name = Path(light["files"][0]["dest"]).name
    (tmp_path / name).write_bytes(b"gguf")
    (tmp_path / "gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf").write_bytes(b"gguf")
    found = discover(str(tmp_path))
    assert found["light"] == name
    low = select_ai({"model_tier": "auto"}, str(tmp_path), 4 * GB)
    assert low["tier"] == "light"
    assert low["model_name"] == name
    mid = select_ai({"model_tier": "auto"}, str(tmp_path), LIGHT_RAM_BYTES)
    assert mid["tier"] == "e4b"


def test_space_check_refuses_the_lightweight_model_when_the_drive_cannot_hold_it(monkeypatch):
    files = by_id()["ai-gemma3-1b"]["files"]
    need = sum(f["size"] for f in files)

    class Usage:
        def __init__(self, free):
            self.free, self.total, self.used = free, free, 0

    class Dummy:
        def _have(self, f):
            return 0

    monkeypatch.setattr(downloader.winsys, "filesystem_type", lambda path: "exFAT")
    monkeypatch.setattr(downloader.shutil, "disk_usage", lambda path: Usage(GB))
    with pytest.raises(ValueError, match="Not enough space"):
        downloader.Downloader.space_check(Dummy(), files)

    monkeypatch.setattr(downloader.shutil, "disk_usage", lambda path: Usage(need + 4 * GB))
    got_need, free = downloader.Downloader.space_check(Dummy(), files)
    assert got_need == need
    assert free > need

    # The 806 MB file is under the 4 GiB FAT32 limit, so the filesystem check allows it.
    monkeypatch.setattr(downloader.winsys, "filesystem_type", lambda path: "FAT32")
    again, _free = downloader.Downloader.space_check(Dummy(), files)
    assert again == need


def test_downloaded_names_match_what_the_selector_loads(tmp_path):
    big = by_id()["ai-gemma4-26b"]
    for f in big["files"]:
        (tmp_path / Path(f["dest"]).name).write_bytes(b"gguf")
    (tmp_path / "gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf").write_bytes(b"gguf")
    found = discover(str(tmp_path))
    assert found["26b"] == "gemma-4-26B-A4B-it-UD-Q4_K_XL.gguf"
    assert found["26b_mmproj"] == "gemma-4-26B-A4B-it-mmproj-F16.gguf"
    low = select_ai({"model_tier": "26b"}, str(tmp_path), 16 * GB)
    assert low["tier"] == "e4b"
    assert low["model_name"].startswith("gemma-4-E4B")
    high = select_ai({"model_tier": "auto"}, str(tmp_path), STRONG_RAM_BYTES)
    assert high["tier"] == "26b"
    assert high["model_name"] == found["26b"]


def test_space_check_refuses_26b_when_the_drive_cannot_hold_it(monkeypatch):
    files = by_id()["ai-gemma4-26b"]["files"]
    need = sum(f["size"] for f in files)

    class Usage:
        def __init__(self, free):
            self.free, self.total, self.used = free, free, 0

    class Dummy:
        def _have(self, f):
            return 0

    monkeypatch.setattr(downloader.winsys, "filesystem_type", lambda path: "exFAT")
    monkeypatch.setattr(downloader.shutil, "disk_usage", lambda path: Usage(10 * GB))
    with pytest.raises(ValueError, match="Not enough space"):
        downloader.Downloader.space_check(Dummy(), files)

    monkeypatch.setattr(downloader.shutil, "disk_usage", lambda path: Usage(need + 4 * GB))
    got_need, free = downloader.Downloader.space_check(Dummy(), files)
    assert got_need == need
    assert free > need

    monkeypatch.setattr(downloader.winsys, "filesystem_type", lambda path: "FAT32")
    with pytest.raises(ValueError, match="FAT32"):
        downloader.Downloader.space_check(Dummy(), files)
