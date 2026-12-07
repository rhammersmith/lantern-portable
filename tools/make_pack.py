#!/usr/bin/env python3
"""Zip built data into a downloadable pack + manifest for the in-app downloader (see docs/PACKS.md).

  python tools/make_pack.py --id routes-california --title "..." --tag packs-california \
      --add graph-california --add places.db --notice NOTICE.txt --out packs/

Writes <id>.zip (or <id>.zip.001, .002 ... when larger than --split MB, because GitHub release assets must stay
under 2 GiB) and <id>.json listing each part's size and sha256. Install target is data/<--to>.
"""
import argparse, hashlib, json, os, time, zipfile

ap = argparse.ArgumentParser()
ap.add_argument("--id", required=True); ap.add_argument("--title", default="")
ap.add_argument("--tag", required=True); ap.add_argument("--repo", default="rhammersmith/lantern-portable")
ap.add_argument("--add", action="append", required=True); ap.add_argument("--notice", default="")
ap.add_argument("--to", default="maps"); ap.add_argument("--out", default="packs")
ap.add_argument("--split", type=float, default=1900, help="MB per part")
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
zname = f"{a.id}.zip"
zpath = os.path.join(a.out, zname)
with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as z:
    for item in a.add:
        base = os.path.dirname(os.path.abspath(item))
        if os.path.isdir(item):
            for root, _, files in os.walk(item):
                for f in sorted(files):
                    p = os.path.join(root, f)
                    if ".box-store-snap" in f or not os.path.exists(p):   # skip transient files from backup/snapshot tools
                        continue
                    z.write(p, os.path.relpath(p, base).replace(os.sep, "/"))
        else:
            z.write(item, os.path.basename(item))
    if a.notice:
        z.write(a.notice, f"{a.id}-LICENSE.txt")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(8 << 20), b""): h.update(b)
    return h.hexdigest()


size, limit = os.path.getsize(zpath), int(a.split * 1024 * 1024)
parts = []
if size <= limit:
    parts.append(zname)
else:
    with open(zpath, "rb") as f:
        i = 1
        while True:
            b = f.read(limit)
            if not b: break
            pn = f"{zname}.{i:03d}"
            with open(os.path.join(a.out, pn), "wb") as o: o.write(b)
            parts.append(pn); i += 1
    os.remove(zpath)
url = f"https://github.com/{a.repo}/releases/download/{a.tag}/"
files = [{"url": url + p, "dest": f"downloads/{p}", "size": os.path.getsize(os.path.join(a.out, p)), "sha256": sha(os.path.join(a.out, p))} for p in parts]
manifest = {"id": a.id, "title": a.title, "built": time.strftime("%Y-%m-%d"), "files": files,
            "unzip": {"to": a.to, "name": zname}, "total_size": sum(f["size"] for f in files)}
json.dump(manifest, open(os.path.join(a.out, f"{a.id}.json"), "w"), indent=1)
print(json.dumps(manifest, indent=1))
