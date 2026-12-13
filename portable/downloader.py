"""ZIM and add-on downloads: Kiwix OPDS catalog browsing, resumable HTTP downloads, size and checksum checks,
a free-space guard, then installation (library rebuild, AI start, pack unzip)."""
import hashlib, json, logging, os, re, shutil, threading, time, uuid, zipfile
import xml.etree.ElementTree as ET

import httpx

from . import core_library, library, paths, winsys

log = logging.getLogger("lantern.downloader")
CATALOG = "https://library.kiwix.org/catalog/v2"
NS = {"a": "http://www.w3.org/2005/Atom", "dc": "http://purl.org/dc/terms/", "m": "urn:ietf:params:xml:ns:metalink"}
UA = {"User-Agent": "LanternPortable/0.1 (+https://github.com/rhammersmith/lantern-portable)"}
FAT32_MAX = 4 * 1024**3 - 1
_cache = {}


def _get(url, params=None, timeout=30):
    with httpx.Client(headers=UA, follow_redirects=True, timeout=timeout) as c:
        r = c.get(url, params=params)
        r.raise_for_status()
        return r


def _cached(key, ttl, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    v = fn(); _cache[key] = (time.time(), v)
    return v


# ------------------------------------------------------------------ catalog
def parse_entries(xml_bytes):
    root = ET.fromstring(xml_bytes)
    total = int(root.findtext("a:totalResults", "0", NS) or 0)
    out = []
    for e in root.findall("a:entry", NS):
        acq = next((l for l in e.findall("a:link", NS) if l.get("rel", "").endswith("acquisition/open-access")), None)
        if acq is None:
            continue
        thumb = next((l.get("href") for l in e.findall("a:link", NS) if l.get("rel", "").endswith("image/thumbnail")), "")
        preview = next((l.get("href") for l in e.findall("a:link", NS) if l.get("type") == "text/html"), "")
        meta4 = acq.get("href", "")
        fname = os.path.basename(meta4[:-6] if meta4.endswith(".meta4") else meta4)
        tags = (e.findtext("a:tags", "", NS) or "").split(";")
        out.append({
            "id": (e.findtext("a:id", "", NS) or "").replace("urn:uuid:", ""),
            "title": e.findtext("a:title", "", NS), "summary": e.findtext("a:summary", "", NS),
            "language": e.findtext("a:language", "", NS), "name": e.findtext("a:name", "", NS),
            "flavour": e.findtext("a:flavour", "", NS), "category": e.findtext("a:category", "", NS),
            "tags": [t for t in tags if t and not t.startswith("_")],
            "articles": int(e.findtext("a:articleCount", "0", NS) or 0),
            "updated": (e.findtext("a:updated", "", NS) or "")[:10],
            "author": e.findtext("a:author/a:name", "", NS), "publisher": e.findtext("a:publisher/a:name", "", NS),
            "size": int(acq.get("length") or 0), "meta4": meta4, "file": fname,
            "thumb": ("https://library.kiwix.org" + thumb) if thumb.startswith("/") else thumb, "preview": preview,
            "installed": os.path.exists(os.path.join(paths.ZIMS, fname)),
        })
    return total, out


def catalog(q="", lang="", category="", name="", start=0, count=30):
    params = {"start": max(0, int(start)), "count": max(1, min(100, int(count)))}
    if q: params["q"] = q
    if lang: params["lang"] = lang
    if category: params["category"] = category
    if name: params["name"] = name
    key = "cat:" + json.dumps(params, sort_keys=True)
    total, items = _cached(key, 900, lambda: parse_entries(_get(f"{CATALOG}/entries", params).content))
    for it in items:
        it["installed"] = os.path.exists(os.path.join(paths.ZIMS, it["file"]))
    return {"total": total, "start": params["start"], "items": items}


def languages():
    def load():
        root = ET.fromstring(_get(f"{CATALOG}/languages").content)
        out = []
        for e in root.findall("a:entry", NS):
            code = e.findtext("dc:language", "", NS)
            if not code:
                m = re.search(r"lang=([a-z,]+)", "".join(l.get("href", "") for l in e.findall("a:link", NS)))
                code = m.group(1) if m else ""
            cnt = e.findtext("{http://purl.org/dc/terms/}count") or ""
            if code:
                out.append({"code": code, "name": e.findtext("a:title", code, NS), "count": cnt})
        return sorted(out, key=lambda x: x["name"])
    return _cached("langs", 86400, load)


def categories():
    def load():
        root = ET.fromstring(_get(f"{CATALOG}/categories").content)
        return [e.findtext("a:title", "", NS) for e in root.findall("a:entry", NS) if e.findtext("a:title", "", NS)]
    return _cached("cats", 86400, load)


def metalink(url):
    """Size, checksums and mirror URLs from a Kiwix .meta4 file."""
    root = ET.fromstring(_get(url).content)
    f = root.find("m:file", NS)
    if f is None:
        raise ValueError("no file in metalink")
    hashes = {h.get("type"): (h.text or "").strip().lower() for h in f.findall("m:hash", NS)}
    urls = sorted(((int(u.get("priority", "99") or 99), (u.text or "").strip()) for u in f.findall("m:url", NS)))
    return {"name": f.get("name"), "size": int(f.findtext("m:size", "0", NS) or 0),
            "sha256": hashes.get("sha-256", ""), "md5": hashes.get("md5", ""), "urls": [u for _, u in urls if u]}


# ------------------------------------------------------------------ add-ons
def addons_def():
    with open(os.path.join(paths.CODE, "addons.json"), encoding="utf-8") as f:
        return json.load(f)


def addon_installed(a):
    chk = a.get("installed_if") or []
    return bool(chk) and all(os.path.exists(paths.data_path(c)) for c in chk)


def addon_files(a):
    """Resolve an add-on into download files. Packs publish a manifest (see docs/PACKS.md)."""
    if a.get("manifest"):
        m = _get(a["manifest"]).json()
        return m.get("files", []), m
    return a.get("files", []), a


def addons_list():
    out = []
    for a in addons_def()["addons"]:
        d = {k: a.get(k) for k in ("id", "title", "kind", "summary", "license", "license_url", "source", "attribution", "size_hint")}
        d["installed"] = addon_installed(a)
        out.append(d)
    return out


# ------------------------------------------------------------------ jobs
class Job:
    def __init__(self, kind, title, files, install, ref=None):
        self.id = uuid.uuid4().hex[:10]
        self.kind, self.title, self.files, self.install, self.ref = kind, title, files, install, ref or {}
        self.state, self.error, self.done, self.speed, self.created = "queued", "", 0, 0, time.time()
        self.total = sum(int(f.get("size") or 0) for f in files)
        self.cur_file = ""

    def public(self):
        return {"id": self.id, "kind": self.kind, "title": self.title, "state": self.state, "error": self.error,
                "done": self.done, "total": self.total, "speed": self.speed, "file": self.cur_file}

    def save_form(self):
        return {"id": self.id, "kind": self.kind, "title": self.title, "files": self.files, "install": self.install,
                "ref": self.ref, "state": self.state, "error": self.error}


class Cancelled(Exception):
    pass


class Downloader:
    def __init__(self, on_library_change, on_ai_installed, on_routes_installed, on_embed_installed=None):
        self.jobs, self.q, self.lock = [], [], threading.Lock()
        self.wake = threading.Event()
        self.hooks = {"library": on_library_change, "ai": on_ai_installed, "routes": on_routes_installed,
                      "embed": on_embed_installed}
        self.state_file = os.path.join(paths.DATA, "downloads.json")
        self._load()
        threading.Thread(target=self._worker, daemon=True, name="downloader").start()

    # persistence: unfinished jobs come back as "paused" after a restart
    def _load(self):
        try:
            for d in json.load(open(self.state_file, encoding="utf-8")):
                if d.get("state") in ("done", "cancelled"):
                    continue
                j = Job(d["kind"], d["title"], d["files"], d["install"], d.get("ref"))
                j.id, j.state, j.error = d["id"], "paused", d.get("error", "")
                j.done = sum(self._have(f) for f in j.files)
                self.jobs.append(j)
        except (OSError, ValueError, KeyError):
            pass

    def _save(self):
        tmp = self.state_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump([j.save_form() for j in self.jobs if j.state not in ("done", "cancelled")], f)
        os.replace(tmp, self.state_file)

    def list(self):
        return [j.public() for j in sorted(self.jobs, key=lambda j: j.created, reverse=True)]

    def get(self, jid):
        return next((j for j in self.jobs if j.id == jid), None)

    @staticmethod
    def _dest(f):
        return paths.data_path(f["dest"])

    def _part(self, f):
        return os.path.join(paths.PARTS, os.path.basename(self._dest(f)) + ".part")

    def _have(self, f):
        d, p = self._dest(f), self._part(f)
        if os.path.exists(d) and (not f.get("size") or os.path.getsize(d) == int(f["size"])):
            return int(f.get("size") or os.path.getsize(d))
        return os.path.getsize(p) if os.path.exists(p) else 0

    def space_check(self, files):
        """Raise ValueError if the download would leave less than the free-space guard, or can't fit on FAT32."""
        guard = float(paths.settings().get("free_space_guard_gb", 3)) * 1024**3
        need = sum(max(0, int(f.get("size") or 0) - self._have(f)) for f in files)
        free = shutil.disk_usage(paths.DATA).free
        if free - need < guard:
            raise ValueError(f"Not enough space: this needs {need/1e9:.1f} GB, the drive has {free/1e9:.1f} GB free, "
                             f"and Lantern keeps {guard/1024**3:.0f} GB free.")
        fs = winsys.filesystem_type(paths.DATA).upper()
        big = [f for f in files if int(f.get("size") or 0) > FAT32_MAX]
        if fs in ("FAT32", "FAT", "VFAT", "MSDOS") and big:
            raise ValueError("This drive is formatted FAT32, which can't hold files over 4 GB. "
                             "Reformat it as exFAT (see the README) to download this.")
        return need, free

    def add(self, kind, title, files, install, ref=None):
        for j in self.jobs:
            if j.title == title and j.state in ("queued", "downloading", "verifying", "installing", "paused"):
                raise ValueError("That download is already in the list.")
        self.space_check(files)
        j = Job(kind, title, files, install, ref)
        with self.lock:
            self.jobs.append(j); self.q.append(j)
        self._save(); self.wake.set()
        return j

    def add_core_zim(self, filename, replace=False):
        """Queue one native core-library pack from the pinned GitHub release, with its SHA-256."""
        spec = core_library.download_file(filename)
        dest = os.path.join(paths.ZIMS, spec["filename"])
        if not replace and core_library.is_installed(paths.ZIMS, spec):
            raise ValueError("That book is already installed.")
        if replace and os.path.isfile(dest):
            try:
                os.remove(dest)
            except OSError as exc:
                raise ValueError("That file is in use. Quit the library and try again.") from exc
        f = {"url": spec["url"], "dest": spec["dest"], "size": spec["size"], "sha256": spec["sha256"]}
        return self.add("zim", spec["title"], [f], "library", {"file": spec["filename"], "core": True})

    def add_missing_core(self):
        """Queue every core pack that is not already the published size on this drive."""
        missing = [p for p in core_library.packs() if not core_library.is_installed(paths.ZIMS, p)]
        specs = [{"dest": f"zims/{p['filename']}", "size": p["size"], "sha256": p["sha256"]} for p in missing]
        if not specs:
            return {"queued": [], "errors": []}
        self.space_check(specs)
        queued, errors = [], []
        for p in missing:
            try:
                queued.append(self.add_core_zim(p["filename"]).public())
            except ValueError as e:
                errors.append({"file": p["filename"], "error": str(e)})
        return {"queued": queued, "errors": errors}

    def add_zim(self, meta4, title=""):
        known = core_library.pack_by_url(meta4)
        if known:
            return self.add_core_zim(known["filename"])
        if not meta4.startswith("https://") or not re.search(r"\.zim(\.meta4)?$", meta4):
            raise ValueError("Not a Kiwix ZIM link.")
        m = metalink(meta4) if meta4.endswith(".meta4") else {"name": os.path.basename(meta4), "size": 0, "sha256": "", "md5": "", "urls": []}
        name = os.path.basename(m["name"] or meta4[:-6])
        if not re.fullmatch(r"[\w.\-]+\.zim", name):
            raise ValueError("Unexpected file name.")
        if os.path.exists(os.path.join(paths.ZIMS, name)):
            raise ValueError("That book is already installed.")
        direct = meta4[:-6] if meta4.endswith(".meta4") else meta4
        f = {"url": direct, "mirrors": m["urls"][:5], "dest": f"zims/{name}", "size": m["size"],
             "sha256": m["sha256"], "md5": m["md5"]}
        return self.add("zim", title or name, [f], "library", {"file": name})

    def add_addon(self, aid):
        a = next((x for x in addons_def()["addons"] if x["id"] == aid), None)
        if not a:
            raise ValueError("Unknown add-on.")
        files, meta = addon_files(a)
        files = [dict(f) for f in files]
        for f in files:
            if not re.fullmatch(r"[\w./\-]+", f.get("dest", "")) or ".." in f["dest"]:
                raise ValueError("Bad add-on file entry.")
        return self.add("addon", a["title"], files, a.get("install", "none"), {"addon": aid, "unzip": meta.get("unzip")})

    def action(self, jid, what):
        j = self.get(jid)
        if not j:
            raise ValueError("No such download.")
        if what == "pause" and j.state in ("queued", "downloading"):
            j.state = "pausing" if j.state == "downloading" else "paused"
        elif what == "resume" and j.state in ("paused", "error"):
            self.space_check(j.files)
            j.state, j.error = "queued", ""
            with self.lock:
                if j not in self.q: self.q.append(j)
            self.wake.set()
        elif what == "cancel":
            if j.state == "downloading":
                j.state = "cancelling"
            else:
                j.state = "cancelled"; self._cleanup(j)
        elif what == "dismiss" and j.state in ("done", "cancelled", "error"):
            self.jobs.remove(j)
        self._save()

    def _cleanup(self, j):
        for f in j.files:
            try: os.remove(self._part(f))
            except OSError: pass

    # ------------------------------------------------------------------ worker
    def _worker(self):
        while True:
            self.wake.wait(2); self.wake.clear()
            with self.lock:
                j = self.q.pop(0) if self.q else None
            if not j or j.state != "queued":
                continue
            try:
                self._run(j)
            except Cancelled:
                if j.state == "cancelling":
                    j.state = "cancelled"; self._cleanup(j)
                else:
                    j.state = "paused"
            except Exception as e:
                log.exception("download %s", j.title)
                j.state, j.error = "error", str(e)[:300]
            j.speed = 0
            self._save()

    def _run(self, j):
        j.state = "downloading"
        for f in j.files:
            self._fetch(j, f)
        j.state = "installing"
        self._install(j)
        j.state, j.done = "done", j.total
        log.info("installed %s", j.title)

    def _hasher(self, f):
        return hashlib.sha256() if f.get("sha256") else hashlib.md5() if f.get("md5") else None

    def _fetch(self, j, f):
        dest, part, size = self._dest(f), self._part(f), int(f.get("size") or 0)
        j.cur_file = os.path.basename(dest)
        base_done = sum(self._have(x) for x in j.files if x is not f)
        if os.path.exists(dest) and (not size or os.path.getsize(dest) == size):
            return
        h = self._hasher(f)
        have = os.path.getsize(part) if os.path.exists(part) else 0
        if size and have > size:
            os.remove(part); have = 0
        if have and h:
            j.state = "verifying"
            with open(part, "rb") as fh:
                for chunk in iter(lambda: fh.read(4 << 20), b""):
                    self._check(j); h.update(chunk)
        j.state = "downloading"
        urls = [f["url"]] + [u for u in f.get("mirrors", []) if u != f["url"]]
        tries, t_last, b_last = 0, time.time(), have
        while size == 0 or have < size:
            url = urls[tries % len(urls)]
            hdr = dict(UA)
            if have:
                hdr["Range"] = f"bytes={have}-"
            try:
                with httpx.stream("GET", url, headers=hdr, follow_redirects=True,
                                  timeout=httpx.Timeout(30, read=120)) as r:
                    if r.status_code == 416 and size and have >= size:
                        break
                    if have and r.status_code == 200:      # server ignored the range: start over
                        have, h = 0, self._hasher(f)
                    elif r.status_code not in (200, 206):
                        raise IOError(f"HTTP {r.status_code} from {httpx.URL(url).host}")
                    if not size:
                        size = int(r.headers.get("content-length") or 0) + have
                        f["size"] = size; j.total = sum(int(x.get("size") or 0) for x in j.files)
                    with open(part, "ab" if have else "wb") as out:
                        for chunk in r.iter_bytes(1 << 20):
                            self._check(j)
                            out.write(chunk); have += len(chunk)
                            if h: h.update(chunk)
                            j.done = base_done + have
                            now = time.time()
                            if now - t_last >= 2:
                                j.speed = int((have - b_last) / (now - t_last)); t_last, b_last = now, have
                if size == 0 or have >= size:
                    break
            except (httpx.HTTPError, IOError) as e:
                if isinstance(e, Cancelled):
                    raise
                tries += 1
                log.warning("download %s: %s (try %d)", j.cur_file, e, tries)
                if tries >= 8:
                    raise IOError(f"Download kept failing: {e}")
                time.sleep(min(60, 3 * tries))
        j.state = "verifying"
        got = os.path.getsize(part)
        if size and got != size:
            raise IOError(f"Size mismatch for {j.cur_file}: got {got}, expected {size}.")
        if h:
            want = (f.get("sha256") or f.get("md5")).lower()
            if h.hexdigest() != want:
                os.remove(part)
                raise IOError(f"Checksum mismatch for {j.cur_file}; the partial file was removed. Try again.")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        os.replace(part, dest)
        j.state = "downloading"

    @staticmethod
    def _check(j):
        if j.state in ("pausing", "cancelling"):
            raise Cancelled()

    def _install(self, j):
        unzip = (j.ref or {}).get("unzip")
        if unzip:
            parts = [self._dest(f) for f in j.files]
            target = paths.data_path(unzip.get("to", "maps"))
            zpath = parts[0]
            if len(parts) > 1:                      # split pack: join the parts back into one zip
                zpath = os.path.join(paths.PARTS, unzip.get("name", "pack.zip"))
                with open(zpath, "wb") as out:
                    for p in parts:
                        with open(p, "rb") as fh: shutil.copyfileobj(fh, out, 8 << 20)
                        os.remove(p)
            self._extract(zpath, target)
            os.remove(zpath)
        hook = self.hooks.get(j.install)
        if hook:
            hook()

    @staticmethod
    def _extract(zpath, target):
        root = os.path.realpath(target)
        with zipfile.ZipFile(zpath) as z:
            for m in z.infolist():
                out = os.path.realpath(os.path.join(root, m.filename))
                if not out.startswith(root + os.sep) and out != root:
                    raise IOError("Unsafe path in pack.")
            z.extractall(root)


def delete_zim(fname):
    if not re.fullmatch(r"[\w.\-]+\.zim", fname):
        raise ValueError("Bad file name.")
    p = os.path.join(paths.ZIMS, fname)
    if not os.path.exists(p):
        raise ValueError("Not installed.")
    os.remove(p)


def installed_zims():
    out = []
    for z in library.zim_files():
        out.append({"file": os.path.basename(z), "size": os.path.getsize(z)})
    return out
