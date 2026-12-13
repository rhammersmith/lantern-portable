"""The Lantern core library: 12 native reference ZIMs pinned in lantern_core_library.json.

The Windows release zip copies these into data/zims. Downloads and first-run setup read the same
file so a pack can be re-downloaded or checked against its SHA-256.
"""
import hashlib
import json
import os
import re
import zipfile

from . import paths

MANIFEST_NAME = "lantern_core_library.json"
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_FILE = re.compile(r"^[A-Za-z0-9][\w.\-]*$")
_ZIM = re.compile(r"^[A-Za-z0-9][\w.\-]*\.zim$")


def manifest_path():
    return os.path.join(paths.CODE, MANIFEST_NAME)


def validate(data):
    """Raise ValueError when the manifest is not safe to download or extract."""
    if not isinstance(data, dict):
        raise ValueError("Core library manifest must be an object.")
    tag = str(data.get("tag") or "")
    base = str(data.get("base_url") or "")
    release = str(data.get("release_url") or "")
    if not tag or "/" in tag or ".." in tag:
        raise ValueError("Core library tag is missing.")
    if not base.startswith("https://") or not base.endswith("/"):
        raise ValueError("Core library base_url must be an https URL ending in /.")
    if not release.startswith("https://") or f"/tag/{tag}" not in release:
        raise ValueError("Core library release_url must be the https page for that tag.")
    bundle = data.get("bundle") or {}
    _check_name(bundle.get("filename"), ".zip")
    _check_sha(bundle.get("sha256"))
    if int(bundle.get("size") or 0) <= 0:
        raise ValueError("Core library bundle size is missing.")
    zims = data.get("zims")
    if not isinstance(zims, list) or not zims:
        raise ValueError("Core library manifest has no ZIMs.")
    seen = set()
    for z in zims:
        if not isinstance(z, dict):
            raise ValueError("Core library entry must be an object.")
        name = str(z.get("filename") or "")
        _check_name(name, ".zim")
        if name in seen:
            raise ValueError(f"Duplicate core library file: {name}")
        seen.add(name)
        _check_sha(z.get("sha256"))
        if int(z.get("size") or 0) <= 0:
            raise ValueError(f"Core library size is missing for {name}.")
        for key in ("title", "category", "description"):
            if not str(z.get(key) or "").strip():
                raise ValueError(f"Core library {key} is missing for {name}.")
    return data


def _check_sha(value):
    if not _HEX64.fullmatch(str(value or "")):
        raise ValueError("SHA-256 must be 64 hex characters.")


def _check_name(name, suffix):
    name = str(name or "")
    if not _FILE.fullmatch(name) or not name.endswith(suffix) or ".." in name:
        raise ValueError(f"Bad library file name: {name}")


def load(path=None):
    with open(path or manifest_path(), encoding="utf-8") as f:
        data = json.load(f)
    return validate(data)


def file_url(data, filename):
    filename = str(filename or "")
    if not _FILE.fullmatch(filename) or ".." in filename:
        raise ValueError(f"Bad library file name: {filename}")
    return data["base_url"] + filename


def packs(data=None):
    data = data or load()
    out = []
    for z in data["zims"]:
        out.append({
            "filename": z["filename"],
            "name": z["filename"],
            "title": z["title"],
            "category": z["category"],
            "description": z["description"],
            "size": int(z["size"]),
            "sha256": z["sha256"],
            "url": file_url(data, z["filename"]),
        })
    return out


def pack(filename, data=None):
    filename = os.path.basename(str(filename or "").replace("\\", "/"))
    return next((p for p in packs(data) if p["filename"] == filename), None)


def pack_by_url(url, data=None):
    url = str(url or "")
    return next((p for p in packs(data) if p["url"] == url), None)


def bundle_info(data=None):
    data = data or load()
    b = data["bundle"]
    return {
        "filename": b["filename"],
        "size": int(b["size"]),
        "sha256": b["sha256"],
        "url": file_url(data, b["filename"]),
    }


def download_file(filename, data=None):
    """The downloader record for one core pack: direct URL, size, and SHA-256."""
    item = pack(filename, data)
    if not item:
        raise ValueError("That isn't one of the Lantern core library packs.")
    return {
        "filename": item["filename"],
        "title": item["title"],
        "url": item["url"],
        "dest": f"zims/{item['filename']}",
        "size": item["size"],
        "sha256": item["sha256"],
    }


def is_installed(zims_dir, item):
    """True when data/zims holds this pack at the published size. The hash is a separate check."""
    name = os.path.basename(str(item.get("filename") or item.get("name") or "").replace("\\", "/"))
    size = int(item.get("size") or 0)
    if not _ZIM.fullmatch(name) or size <= 0:
        return False
    path = os.path.join(zims_dir, name)
    try:
        return os.path.isfile(path) and os.path.getsize(path) == size
    except OSError:
        return False


def catalog(zims_dir, data=None):
    data = data or load()
    items = []
    for p in packs(data):
        row = dict(p)
        row["installed"] = is_installed(zims_dir, p)
        items.append(row)
    installed = sum(1 for i in items if i["installed"])
    return {
        "id": data.get("id") or data["tag"],
        "tag": data["tag"],
        "title": data.get("title") or "Core library",
        "summary": data.get("summary") or "",
        "license": data.get("license") or "",
        "release_url": data["release_url"],
        "base_url": data["base_url"],
        "ready": bool(items) and installed == len(items),
        "installed": installed,
        "total": len(items),
        "size": sum(i["size"] for i in items),
        "packs": items,
    }


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_file(path, sha256, size=None):
    if size is not None and os.path.getsize(path) != int(size):
        raise ValueError(
            f"Size mismatch for {os.path.basename(path)}: got {os.path.getsize(path)}, expected {int(size)}.")
    got = sha256_file(path)
    if got != str(sha256).lower():
        raise ValueError(f"SHA-256 mismatch for {os.path.basename(path)}.")
    return got


def verify_bundle_archive(path, data=None):
    info = bundle_info(data)
    verify_file(path, info["sha256"], info["size"])
    return info


def verify_dir(zims_dir, data=None):
    """Hash every installed core pack. Missing files are reported, not raised."""
    data = data or load()
    out = []
    for z in data["zims"]:
        path = os.path.join(zims_dir, z["filename"])
        row = {"filename": z["filename"], "title": z["title"], "ok": False, "status": "missing"}
        if os.path.isfile(path):
            try:
                if os.path.getsize(path) != int(z["size"]):
                    row["status"] = "size"
                elif sha256_file(path) == z["sha256"]:
                    row["ok"] = True
                    row["status"] = "ok"
                else:
                    row["status"] = "mismatch"
            except OSError:
                row["status"] = "error"
        out.append(row)
    return out


def _parts(filename):
    name = str(filename).replace("\\", "/")
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise ValueError(f"Unsafe path in library zip: {filename}")
    parts = [p for p in name.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise ValueError(f"Unsafe path in library zip: {filename}")
    return parts


def extract_bundle(zip_path, dest_dir, manifest):
    """Extract the manifest's ZIMs into dest_dir and check each size and SHA-256.

    SHA256SUMS.txt at the zip root is left out. A ZIM that is not in the manifest, or not at
    the zip root, or a path that climbs out of the archive, is an error.
    """
    expected = {}
    for z in manifest["zims"]:
        name = z["filename"]
        _check_name(name, ".zim")
        _check_sha(z.get("sha256"))
        expected[name] = z
    os.makedirs(dest_dir, exist_ok=True)
    found = {}
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if info.flag_bits & 0x1:
                raise ValueError("Encrypted zip entries are not supported.")
            parts = _parts(info.filename)
            if not parts or info.is_dir() or str(info.filename).endswith("/"):
                continue
            base = parts[-1]
            if len(parts) == 1 and base == "SHA256SUMS.txt":
                continue
            if base.endswith(".zim") and (len(parts) != 1 or base not in expected):
                if len(parts) != 1:
                    raise ValueError(f"Core library ZIMs must be at the zip root: {info.filename}")
                raise ValueError(f"Unexpected ZIM in library zip: {info.filename}")
            if base not in expected or len(parts) != 1:
                continue
            partial = os.path.join(dest_dir, base + ".partial")
            target = os.path.join(dest_dir, base)
            try:
                with zf.open(info, "r") as src, open(partial, "wb") as out:
                    while True:
                        chunk = src.read(1 << 20)
                        if not chunk:
                            break
                        out.write(chunk)
                verify_file(partial, expected[base]["sha256"], expected[base]["size"])
                os.replace(partial, target)
            except Exception:
                try:
                    os.remove(partial)
                except OSError:
                    pass
                raise
            found[base] = target
    missing = [name for name in expected if name not in found]
    if missing:
        raise ValueError("Library zip is missing: " + ", ".join(missing))
    return [found[name] for name in expected]
