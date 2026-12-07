#!/usr/bin/env python3
"""Download the pinned Windows runtimes (runtimes.json), check their sha256, and unpack them into <drive>/runtime/.

  python tools/fetch_runtimes.py --dest dist/Lantern [--cache .runtime-cache] [--test-assets DIR]

--test-assets also fetches the tiny CI test files (a test ZIM, a small OSM extract, a tiny GGUF) into DIR.
On Windows, the Microsoft C++ runtime DLLs (msvcp140, vcruntime140, vcruntime140_1) are copied app-locally next to
kiwix-serve and llama-server so they start on PCs without the Visual C++ Redistributable.
"""
import argparse, fnmatch, hashlib, json, os, shutil, sys, urllib.request, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VCRT = ["msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"]


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fetch(url, want, cache):
    os.makedirs(cache, exist_ok=True)
    p = os.path.join(cache, want[:16] + "-" + os.path.basename(url.split("?")[0]).replace("%2B", "+"))
    if not (os.path.exists(p) and sha256(p) == want):
        print("download", url, flush=True)
        req = urllib.request.Request(url, headers={"User-Agent": "lantern-portable-build"})
        with urllib.request.urlopen(req, timeout=300) as r, open(p + ".tmp", "wb") as out:
            shutil.copyfileobj(r, out, 1 << 20)
        got = sha256(p + ".tmp")
        if got != want:
            os.remove(p + ".tmp")
            sys.exit(f"CHECKSUM MISMATCH for {url}\n  want {want}\n  got  {got}")
        os.replace(p + ".tmp", p)
    return p


def unpack(zpath, dest, strip=0, keep=None, drop=None, keep_also=None):
    os.makedirs(dest, exist_ok=True)
    with zipfile.ZipFile(zpath) as z:
        for m in z.infolist():
            parts = m.filename.replace("\\", "/").split("/")[strip:]
            if not parts or not parts[-1] or m.is_dir():
                continue
            name = parts[-1]
            if keep and len(parts) == 1 and not any(fnmatch.fnmatch(name, k) for k in keep):
                continue
            if drop and any(fnmatch.fnmatch(name, d) for d in drop) and name not in (keep_also or []):
                continue
            out = os.path.join(dest, *parts)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with z.open(m) as src, open(out, "wb") as f:
                shutil.copyfileobj(src, f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", required=True, help="drive folder (the one with Lantern.exe)")
    ap.add_argument("--cache", default=os.path.join(ROOT, ".runtime-cache"))
    ap.add_argument("--test-assets", default="")
    a = ap.parse_args()
    spec = json.load(open(os.path.join(ROOT, "runtimes.json")))
    rt = os.path.join(a.dest, "runtime")
    versions = {}
    for r in spec["runtimes"]:
        p = fetch(r["url"], r["sha256"], a.cache)
        target = os.path.join(rt, *r["dest"].split("/"))
        if r.get("file"):
            os.makedirs(os.path.dirname(target), exist_ok=True); shutil.copy(p, target)
        else:
            if os.path.exists(target): shutil.rmtree(target)
            unpack(p, target, r.get("strip", 0), r.get("keep"), r.get("drop"), r.get("keep_also"))
            if r.get("vcrt") and os.name == "nt":
                sysdir = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
                for dll in VCRT:
                    src = os.path.join(sysdir, dll)
                    if os.path.exists(src) and not os.path.exists(os.path.join(target, dll)):
                        shutil.copy(src, target)
        versions[r["id"]] = {"version": r["version"], "license": r["license"], "source": r["source"], "sha256": r["sha256"]}
        print("ok", r["id"], r["version"], flush=True)
    json.dump(versions, open(os.path.join(rt, "VERSIONS.json"), "w"), indent=1)
    if a.test_assets:
        for t in spec["test_assets"]:
            p = fetch(t["url"], t["sha256"], a.cache)
            out = os.path.join(a.test_assets, *t["dest"].split("/"))
            os.makedirs(os.path.dirname(out), exist_ok=True); shutil.copy(p, out)
            print("ok test asset", t["id"], flush=True)


if __name__ == "__main__":
    main()
