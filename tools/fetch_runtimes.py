#!/usr/bin/env python3
"""Download the pinned runtimes (runtimes.json), check their sha256, and unpack them into <drive>/runtime/.

  python tools/fetch_runtimes.py --dest dist/Lantern [--platform win64|macos-arm64] [--cache .runtime-cache] [--test-assets DIR]

--test-assets also fetches the tiny CI test files (a test ZIM, a small OSM extract, a tiny GGUF) into DIR.
On Windows, the Microsoft C++ runtime DLLs (msvcp140, vcruntime140, vcruntime140_1) are copied app-locally next to
kiwix-serve and llama-server so they start on PCs without the Visual C++ Redistributable.
Windows files stay in the historical runtime/kiwix, runtime/llama, runtime/jre layout so an unzip over v0.4.1/v0.4.2
keeps working. macOS files go under runtime/macos-arm64/ so Lantern.exe and Lantern.app can share one drive.
"""
import argparse, fnmatch, hashlib, json, os, platform, shutil, sys, tarfile, urllib.request, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VCRT = ["msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"]


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def detect_platform():
    if os.name == "nt":
        return "win64"
    if sys.platform == "darwin":
        machine = platform.machine().lower()
        if machine in ("arm64", "aarch64"):
            return "macos-arm64"
        sys.exit("Lantern Portable macOS builds support Apple Silicon (arm64) only.")
    sys.exit("fetch_runtimes.py supports win64 and macos-arm64. Pass --platform.")


def platform_runtimes(spec, plat):
    platforms = spec.get("platforms") or {}
    entry = platforms.get(plat)
    if entry == "runtimes" or (plat == "win64" and not entry):
        return spec["runtimes"]
    if isinstance(entry, list):
        return entry
    sys.exit(f"runtimes.json has no runtime set for {plat}")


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


def _safe_parts(name, strip):
    parts = name.replace("\\", "/").split("/")
    parts = [p for p in parts if p and p != "."]
    if any(p == ".." for p in parts) or (parts and parts[0].endswith(":")):
        return None
    parts = parts[strip:]
    if not parts or not parts[-1]:
        return None
    return parts


def _keep_name(name, keep, drop, keep_also):
    if keep and not any(fnmatch.fnmatch(name, k) for k in keep):
        return False
    if drop and any(fnmatch.fnmatch(name, d) for d in drop) and name not in (keep_also or []):
        return False
    return True


def unpack_zip(zpath, dest, strip=0, keep=None, drop=None, keep_also=None):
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


def unpack_tar(tpath, dest, strip=0, keep=None, drop=None, keep_also=None):
    """Unpack a .tar.gz, keeping Unix mode bits and relative dylib symlinks (llama.cpp macOS builds use those)."""
    os.makedirs(dest, exist_ok=True)
    dest_abs = os.path.abspath(dest)
    with tarfile.open(tpath, "r:*") as t:
        for m in t.getmembers():
            parts = _safe_parts(m.name, strip)
            if not parts:
                continue
            name = parts[-1]
            if (keep or drop) and len(parts) == 1 and not _keep_name(name, keep, drop, keep_also):
                continue
            out = os.path.abspath(os.path.join(dest, *parts))
            if out != dest_abs and not out.startswith(dest_abs + os.sep):
                sys.exit(f"refusing to extract {m.name} outside {dest}")
            if m.isdir():
                os.makedirs(out, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(out), exist_ok=True)
            if m.issym() or m.islnk():
                target = m.linkname.replace("\\", "/")
                if os.path.isabs(target) or ".." in target.split("/"):
                    sys.exit(f"refusing symlink {m.name} -> {m.linkname}")
                if os.path.lexists(out):
                    os.remove(out)
                os.symlink(m.linkname, out)
                continue
            if not m.isfile():
                continue
            src = t.extractfile(m)
            if src is None:
                continue
            with src, open(out, "wb") as f:
                shutil.copyfileobj(src, f)
            os.chmod(out, m.mode & 0o777)


def unpack(archive, dest, strip=0, keep=None, drop=None, keep_also=None):
    lower = archive.lower()
    if lower.endswith(".zip"):
        unpack_zip(archive, dest, strip, keep, drop, keep_also)
    elif lower.endswith(".tar.gz") or lower.endswith(".tgz") or lower.endswith(".tar"):
        unpack_tar(archive, dest, strip, keep, drop, keep_also)
    else:
        sys.exit(f"unsupported archive type: {archive}")


def versions_path(rt, plat):
    if plat == "win64":
        return os.path.join(rt, "VERSIONS.json")
    return os.path.join(rt, plat, "VERSIONS.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", required=True, help="drive folder (the one with Lantern.exe or Lantern.app)")
    ap.add_argument("--platform", default="", help="win64 or macos-arm64 (default: this computer)")
    ap.add_argument("--cache", default=os.path.join(ROOT, ".runtime-cache"))
    ap.add_argument("--test-assets", default="")
    a = ap.parse_args()
    plat = a.platform or detect_platform()
    spec = json.load(open(os.path.join(ROOT, "runtimes.json")))
    rt = os.path.join(a.dest, "runtime")
    versions = {}
    for r in platform_runtimes(spec, plat):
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
    vpath = versions_path(rt, plat)
    os.makedirs(os.path.dirname(vpath), exist_ok=True)
    json.dump(versions, open(vpath, "w"), indent=1)
    if a.test_assets:
        for t in spec["test_assets"]:
            p = fetch(t["url"], t["sha256"], a.cache)
            out = os.path.join(a.test_assets, *t["dest"].split("/"))
            os.makedirs(os.path.dirname(out), exist_ok=True); shutil.copy(p, out)
            print("ok test asset", t["id"], flush=True)


if __name__ == "__main__":
    main()
