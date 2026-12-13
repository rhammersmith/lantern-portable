#!/usr/bin/env python3
"""Download the core-library zip, verify its SHA-256, and extract the ZIMs into <dest>/data/zims.

  python tools/bundle_core_library.py --dest dist/Lantern [--cache .library-cache]

Pull-request builds do not run this. Release tags and workflow_dispatch do, and Actions caches the
zip by the manifest hash. Unit tests cover extraction and checksums with a small zip.
"""
import argparse
import os
import shutil
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from portable import core_library  # noqa: E402


def fetch(url, info, cache):
    os.makedirs(cache, exist_ok=True)
    dest = os.path.join(cache, info["filename"])
    if os.path.isfile(dest):
        try:
            core_library.verify_file(dest, info["sha256"], info["size"])
            print("cached", info["filename"], flush=True)
            return dest
        except ValueError:
            os.remove(dest)
    print("download", url, flush=True)
    req = urllib.request.Request(url, headers={"User-Agent": "lantern-portable-build"})
    tmp = dest + ".tmp"
    try:
        with urllib.request.urlopen(req, timeout=300) as response, open(tmp, "wb") as out:
            shutil.copyfileobj(response, out, 1 << 20)
        core_library.verify_file(tmp, info["sha256"], info["size"])
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    os.replace(tmp, dest)
    return dest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", required=True, help="drive folder (the one with Lantern.exe)")
    ap.add_argument("--cache", default=os.path.join(ROOT, ".library-cache"))
    ap.add_argument("--manifest", default="")
    args = ap.parse_args()
    data = core_library.load(args.manifest or None)
    info = core_library.bundle_info(data)
    try:
        zpath = fetch(info["url"], info, args.cache)
    except ValueError as exc:
        sys.exit(f"CHECKSUM MISMATCH for {info['url']}\n  {exc}")
    zims = os.path.join(args.dest, "data", "zims")
    extracted = core_library.extract_bundle(zpath, zims, data)
    print(f"ok {len(extracted)} core library packs in {zims}", flush=True)


if __name__ == "__main__":
    main()
