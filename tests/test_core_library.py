"""Core library manifest, first-run detection inputs, and zip extraction with SHA-256 checks."""
import hashlib
import re
import zipfile
from pathlib import Path

import pytest

from portable import core_library, downloader

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://github.com/rhammersmith/lantern-portable/releases/download/library-2026-12/"

# Published library-2026-12 assets. The zip is stored (uncompressed) and also contains SHA256SUMS.txt,
# so its size is a few KB above the sum of the ZIMs.
SPEC = [
    ("lantern-disaster-playbooks_en_2026-12.zim", 2608746, "da2126c05ba5a8f1a77397701dafbfdf2416dbb770fb17b119d36bcd197b8790"),
    ("lantern-electronics-repair_en_2026-12.zim", 21637054, "9b1ee7fb35dec9087671de511997f010e5098709c425b728e53e5093fa559b62"),
    ("lantern-emergency-medicine_en_2026-12.zim", 4184646, "d865ec44ca866af6b882021623ecc2c974d93059aaba24fd0eb4efa983874fac"),
    ("lantern-food-preservation_en_2026-12.zim", 14131661, "d58331d526f0d58d16cca289fbac20b6440ca91da85d6b1670481d91918675fb"),
    ("lantern-home-shop-repair_en_2026-12.zim", 25709967, "3bd7586cb2ca0ebd7c8f9a2ac4494008590f65d066469a3a81c4cbc837854078"),
    ("lantern-homesteading_en_2026-12.zim", 2907373, "f04f1d862decaf0068ffc528e1ea988e3e23031463310e4857969b14ba2bbc76"),
    ("lantern-knots-rigging_en_2026-12.zim", 19188309, "fff86acd7ce60086f033ceb3f17bb556c1cb39dea774a31e510b00bd1c6c8f8a"),
    ("lantern-offgrid-power_en_2026-12.zim", 10861320, "325a0a885433a116e7ea21df190948c1bd78e1fac7e7b48ae0bb799f37bf5045"),
    ("lantern-radio-comms_en_2026-12.zim", 5077135, "7d93b37013e63d193f911d977b4ec2879cae9c3b22f952d3ed281157667daf03"),
    ("lantern-vehicle-recovery_en_2026-12.zim", 15936526, "7a2b7f6f4213040554c32ada31a683133a68ce1230647d1db7146ca96c9abaab"),
    ("lantern-wash_en_2026-12.zim", 1033800, "17ffa4e1f71761e56a0064aeecfedccde4fc45cc5ee81f48ecdcbbd2dbd98e36"),
    ("lantern-wilderness-survival_en_2026-12.zim", 14660646, "d62d1ff02d7bf291843cd8667d194b8f3ffaeb14d1176c1651af60d0a5f35989"),
]


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def test_manifest_pins_twelve_packs_sizes_and_checksums(tmp_path):
    data = core_library.load()
    core_library.validate(data)
    assert data["id"] == "library-2026-12"
    assert data["tag"] == "library-2026-12"
    assert data["base_url"] == BASE
    assert data["release_url"] == "https://github.com/rhammersmith/lantern-portable/releases/tag/library-2026-12"
    assert "public domain" in data["license"].lower()
    bundle = core_library.bundle_info(data)
    assert bundle == {
        "filename": "lantern-core-library-2026-12.zip",
        "size": 137940378,
        "sha256": "653b0f683dcf612182dab670b9f5cc2c81a6568e2127d79e93efcbaddb44fba2",
        "url": BASE + "lantern-core-library-2026-12.zip",
    }
    packs = core_library.packs(data)
    assert [(p["filename"], p["size"], p["sha256"]) for p in packs] == SPEC
    assert len(packs) == 12
    assert len({p["filename"] for p in packs}) == 12
    assert sum(p["size"] for p in packs) == 137937183
    for p in packs:
        assert re.fullmatch(r"[0-9a-f]{64}", p["sha256"])
        assert p["url"] == BASE + p["filename"]
        assert p["url"].startswith("https://")
        assert "?" not in p["url"]
        assert p["title"] and p["category"] and p["description"]
        assert ".." not in p["filename"]
    spec = core_library.download_file("lantern-wash_en_2026-12.zim")
    assert spec["dest"] == "zims/lantern-wash_en_2026-12.zim"
    assert spec["sha256"] == SPEC[10][2]
    assert spec["size"] == SPEC[10][1]
    with pytest.raises(ValueError, match="isn't one of"):
        core_library.download_file("wikipedia_en_all_nopic.zim")

    cat = core_library.catalog(str(tmp_path), data)
    assert cat["ready"] is False
    assert cat["installed"] == 0
    assert cat["total"] == 12
    assert cat["release_url"].endswith("/library-2026-12")


def test_installed_follows_the_published_size(tmp_path):
    pack = core_library.pack("lantern-wash_en_2026-12.zim")
    path = tmp_path / pack["filename"]
    path.write_bytes(b"short")
    assert core_library.is_installed(str(tmp_path), pack) is False
    with open(path, "wb") as fh:
        fh.truncate(pack["size"])
    assert core_library.is_installed(str(tmp_path), pack) is True
    cat = core_library.catalog(str(tmp_path))
    wash = next(item for item in cat["packs"] if item["filename"] == pack["filename"])
    assert wash["installed"] is True
    assert cat["installed"] == 1
    assert cat["ready"] is False


def test_extract_bundle_verifies_each_zim_and_skips_the_sums_file(tmp_path):
    body = b"zim-bytes-for-the-unit-test"
    name = "lantern-wash_en_2026-12.zim"
    manifest = {"zims": [{
        "filename": name, "size": len(body), "sha256": _sha(body),
        "title": "Water", "category": "Water", "description": "Water.",
    }]}
    zpath = tmp_path / "lib.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("SHA256SUMS.txt", f"{_sha(body)}  {name}\n")
        zf.writestr(name, body)
        zf.writestr("NOTICE.txt", "kept out of data/zims")
    dest = tmp_path / "zims"
    extracted = core_library.extract_bundle(str(zpath), str(dest), manifest)
    assert [Path(p).name for p in extracted] == [name]
    assert (dest / name).read_bytes() == body
    assert not (dest / "SHA256SUMS.txt").exists()
    assert not (dest / "NOTICE.txt").exists()
    assert list(dest.glob("*.partial")) == []

    rows = core_library.verify_dir(str(dest), manifest)
    assert rows == [{"filename": name, "title": "Water", "ok": True, "status": "ok"}]


def test_extract_bundle_rejects_a_bad_checksum_a_slip_and_a_missing_file(tmp_path):
    body = b"zim-bytes-for-the-unit-test"
    name = "lantern-wash_en_2026-12.zim"
    good = {"filename": name, "size": len(body), "sha256": _sha(body), "title": "Water"}
    zpath = tmp_path / "lib.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr(name, body)
    dest = tmp_path / "zims"
    bad = dict(good, sha256="0" * 64)
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        core_library.extract_bundle(str(zpath), str(dest), {"zims": [bad]})
    assert not (dest / name).exists()
    assert list(dest.glob("*.partial")) == []

    short = dict(good, size=3)
    with pytest.raises(ValueError, match="Size mismatch"):
        core_library.extract_bundle(str(zpath), str(dest), {"zims": [short]})
    assert not (dest / name).exists()

    slip = tmp_path / "slip.zip"
    with zipfile.ZipFile(slip, "w") as zf:
        zf.writestr("../evil.zim", b"nope")
    with pytest.raises(ValueError, match="Unsafe path"):
        core_library.extract_bundle(str(slip), str(tmp_path / "out"), {"zims": []})
    assert not (tmp_path / "evil.zim").exists()

    nested = tmp_path / "nested.zip"
    with zipfile.ZipFile(nested, "w") as zf:
        zf.writestr("books/" + name, body)
    with pytest.raises(ValueError, match="zip root"):
        core_library.extract_bundle(str(nested), str(tmp_path / "nested-out"), {"zims": [good]})

    extra = tmp_path / "extra.zip"
    with zipfile.ZipFile(extra, "w") as zf:
        zf.writestr(name, body)
        zf.writestr("lantern-extra_en_2026-12.zim", b"extra")
    with pytest.raises(ValueError, match="Unexpected ZIM"):
        core_library.extract_bundle(str(extra), str(tmp_path / "extra-out"), {"zims": [good]})

    empty = tmp_path / "empty.zip"
    with zipfile.ZipFile(empty, "w") as zf:
        zf.writestr("SHA256SUMS.txt", "only the sums\n")
    with pytest.raises(ValueError, match="missing"):
        core_library.extract_bundle(str(empty), str(tmp_path / "empty-out"), {"zims": [good]})


def test_verify_dir_reports_size_and_checksum_failures(tmp_path):
    good = b"ok-bytes"
    name = "lantern-wash_en_2026-12.zim"
    other = "lantern-knots-rigging_en_2026-12.zim"
    wrong_size = "lantern-radio-comms_en_2026-12.zim"
    missing = "lantern-missing_en_2026-12.zim"
    data = {"zims": [
        {"filename": name, "title": "Water", "size": len(good), "sha256": _sha(good)},
        {"filename": other, "title": "Knots", "size": 4, "sha256": _sha(b"knot")},
        {"filename": wrong_size, "title": "Radio", "size": 8, "sha256": _sha(b"radios!!")},
        {"filename": missing, "title": "Missing", "size": 3, "sha256": "ab" * 32},
    ]}
    (tmp_path / name).write_bytes(good)
    (tmp_path / other).write_bytes(b"nope")
    (tmp_path / wrong_size).write_bytes(b"short")
    rows = {row["filename"]: row for row in core_library.verify_dir(str(tmp_path), data)}
    assert rows[name]["status"] == "ok" and rows[name]["ok"] is True
    assert rows[other]["status"] == "mismatch" and rows[other]["ok"] is False
    assert rows[wrong_size]["status"] == "size"
    assert rows[missing]["status"] == "missing"


def test_add_core_zim_pins_the_release_url_and_checksum(monkeypatch, tmp_path):
    zims = tmp_path / "zims"
    parts = tmp_path / "parts"
    zims.mkdir()
    parts.mkdir()
    monkeypatch.setattr(downloader.paths, "DATA", str(tmp_path))
    monkeypatch.setattr(downloader.paths, "ZIMS", str(zims))
    monkeypatch.setattr(downloader.paths, "PARTS", str(parts))
    monkeypatch.setattr(downloader.shutil, "disk_usage", lambda path: type("U", (), {"free": 10**12, "total": 10**12, "used": 0})())
    monkeypatch.setattr(downloader.winsys, "filesystem_type", lambda path: "exFAT")

    class FakeThread:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            pass

    monkeypatch.setattr(downloader.threading, "Thread", FakeThread)
    dl = downloader.Downloader(lambda: None, lambda: None, lambda: None)
    job = dl.add_core_zim("lantern-wash_en_2026-12.zim")
    f = job.files[0]
    assert f["sha256"] == SPEC[10][2]
    assert f["size"] == SPEC[10][1]
    assert f["url"] == BASE + "lantern-wash_en_2026-12.zim"
    assert f["dest"] == "zims/lantern-wash_en_2026-12.zim"
    assert job.install == "library"
    assert job.title == "Water, sanitation, and hygiene"
    job.state = "done"

    direct = dl.add_zim(f["url"], "ignored")
    assert direct.files[0]["sha256"] == f["sha256"]

    with pytest.raises(ValueError, match="isn't one of"):
        dl.add_core_zim("../not-a-pack.zim")

    with open(zims / "lantern-wash_en_2026-12.zim", "wb") as fh:
        fh.truncate(SPEC[10][1])
    with pytest.raises(ValueError, match="already installed"):
        dl.add_core_zim("lantern-wash_en_2026-12.zim")


def test_library_sources_have_no_secrets_tailnet_or_prepper_branding():
    chunks = []
    for rel in (
        "lantern_core_library.json",
        "portable/core_library.py",
        "tools/bundle_core_library.py",
        "portable/web/downloads.js",
        "portable/web/downloads.html",
        "portable/web/setup.js",
    ):
        chunks.append((ROOT / rel).read_text(encoding="utf-8"))
    text = "\n".join(chunks)
    lowered = text.lower()
    assert "prepperdisk" not in lowered
    assert "prepper disk" not in lowered
    assert "tailscale" not in lowered
    assert "100.64." not in text
    for ip in re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", text):
        assert ip.startswith("127."), ip


def test_pull_request_builds_do_not_download_the_library_zip():
    text = (ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
    needle = "python tools/bundle_core_library.py --dest dist/Lantern --cache .library-cache"
    assert needle in text
    idx = text.index(needle)
    window = text[max(0, idx - 400):idx]
    assert "workflow_dispatch" in window
    assert "refs/tags/v" in window
    assert "pull_request" not in window
    assert "core-library-${{ hashFiles('lantern_core_library.json') }}" in text
