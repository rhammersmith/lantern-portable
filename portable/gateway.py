"""The one web server the browser talks to (127.0.0.1 only). It serves the Lantern pages, runs Lantern's Ask and
Preparedness Coach apps in-process, proxies /library to kiwix-serve, and adds the portable API (status, downloads)."""
import asyncio, importlib.util, json, logging, mimetypes, os, secrets, shutil, sqlite3, sys, time

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse

from . import __version__, chat as chatmod, core_library, downloader, library, models, paths, setup, winsys

log = logging.getLogger("lantern.gateway")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/webp", ".webp")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def ensure_dbs():
    """Lantern's Ask opens these read-only; create empty ones (same schema) until a pack provides the real data."""
    pdf = os.path.join(paths.DATA, "index", "pdf.db")
    if not os.path.exists(pdf):
        db = sqlite3.connect(pdf)
        db.executescript("""CREATE TABLE docs(id INTEGER PRIMARY KEY, zim TEXT, path TEXT, title TEXT, n_pages INT, status TEXT, UNIQUE(zim, path));
            CREATE TABLE skipped(zim TEXT, path TEXT, reason TEXT, UNIQUE(zim, path));
            CREATE VIRTUAL TABLE pages USING fts5(title, body, doc_id UNINDEXED, page UNINDEXED, tokenize = 'porter unicode61 remove_diacritics 2');""")
        db.commit(); db.close()
    s = paths.settings()
    places = paths.data_path(s["places_db"])
    if not os.path.exists(places):
        db = sqlite3.connect(places)
        db.executescript("""CREATE VIRTUAL TABLE places USING fts5(name, kind, city, lat UNINDEXED, lon UNINDEXED,
                            rank_hint UNINDEXED, tokenize = 'unicode61 remove_diacritics 2');""")
        db.commit(); db.close()
        open(places + ".empty", "w").close()


class Gateway:
    def __init__(self, mgr, token):
        self.mgr, self.token, self.port = mgr, token, 0
        s = paths.settings()
        ensure_dbs()
        library.ensure_exists()
        os.environ.update({
            "LANTERN_LIBRARY_XML": paths.LIBRARY_XML,
            "LANTERN_PDF_DB": os.path.join(paths.DATA, "index", "pdf.db"),
            "LANTERN_PLACES_DB": paths.data_path(s["places_db"]),
            "LANTERN_ADDRESSES_DB": paths.data_path(s["addresses_db"]),
            "LANTERN_ASK_CONFIG": os.path.join(paths.DATA, "ask_config.json"),
            "LANTERN_MAP_ZIM": library.map_zim(),
            "PREP_DB": os.path.join(paths.DATA, "prep", "prep.db"),
            "PREP_BACKUP_DIR": os.path.join(paths.DATA, "prep", "backups"),
            "PREP_CATALOG": os.path.join(paths.UPSTREAM, "prep", "catalog.json"),
            "PREP_SCENARIOS": os.path.join(paths.UPSTREAM, "prep", "scenarios.json"),
            # optional Grok online mode: the key lives in data/settings.json on the drive (never in the zip)
            "LANTERN_SETTINGS_FILE": paths.SETTINGS,
            "LANTERN_GROK_ENV_FILE": "",
            "LANTERN_CHAT_DIR": os.path.join(paths.TMP, "chat"),
        })
        os.makedirs(os.environ["PREP_BACKUP_DIR"], exist_ok=True)
        os.makedirs(os.environ["LANTERN_CHAT_DIR"], exist_ok=True)
        cfg = os.environ["LANTERN_ASK_CONFIG"]
        if not os.path.exists(cfg):
            shutil.copy(os.path.join(paths.UPSTREAM, "ask", "ask_config.json"), cfg)
        sys.dont_write_bytecode = True
        for sub in ("ask", "prep"):
            d = os.path.join(paths.UPSTREAM, sub)
            if d not in sys.path:
                sys.path.insert(0, d)
        self.ask = _load("lantern_ask_app", os.path.join(paths.UPSTREAM, "ask", "app.py"))
        self.prep = _load("lantern_prep_app", os.path.join(paths.UPSTREAM, "prep", "app.py"))
        self.retrieve = sys.modules["retrieve"]
        self.ask._avg["chat"] = 90.0
        self.ask._avg_n["chat"] = 0
        self.ask._KIND_LABEL["chat"] = "Chat"
        self.ask.ai_label = lambda: (self.mgr.ai.status().get("label") or "Offline model")
        chatmod.install(self.ask.app, self.ask.__dict__)
        self.point_at_services()
        mgr.on_change.append(self.point_at_services)
        self.dl = downloader.Downloader(mgr.library_changed, self._ai_installed, self._routes_installed, self._embed_installed)
        self.api = self._portable_api()
        self.client = None
        self.allowed_hosts = set()

    # ------------------------------------------------------------------ wiring
    def point_at_services(self):
        k, a, r = self.mgr.kiwix, self.mgr.ai, self.mgr.routes
        self.ask.KIWIX_HOST = k.url
        self.ask.LLM = a.url
        self.ask.GH = r.url
        self.ask.MAP_ZIM = library.map_zim()
        self.retrieve.KIWIX = f"{k.url}/library"
        self.retrieve.LLM = f"{a.url}/v1/chat/completions"
        emb = getattr(self.mgr, "embed", None)
        if hasattr(self.retrieve, "EMBED_URL"):
            if emb is not None and emb.state == "running":
                self.retrieve.EMBED_URL = emb.url.rstrip("/") + "/v1/embeddings"
                self.retrieve.EMBED_MODEL = "embed"
            else:
                # An explicit LANTERN_EMBED_URL is kept. Otherwise Ask stays on keyword search.
                self.retrieve.EMBED_URL = os.environ.get("LANTERN_EMBED_URL", "") or ""
        try:   # re-read the book list after a download
            books = self.retrieve._book_ids()
            self.retrieve.BOOKS = books
            skip = tuple(getattr(self.retrieve, "ASK_SKIP", ()))
            if hasattr(self.retrieve, "classify_ids"):
                eng, other = self.retrieve.classify_ids(books)
            else:
                eng = [i for i, (n, _, lang) in books.items() if lang == "eng" and not (skip and n.startswith(skip))]
                other = [i for i, (n, _, lang) in books.items() if lang != "eng" and not (skip and n.startswith(skip))]
            self.retrieve.ENG_IDS[:] = eng
            self.retrieve.OTHER_IDS[:] = other
            self.retrieve.TITLE2NAME.clear(); self.retrieve.TITLE2NAME.update({t: n for n, t, _ in books.values()})
        except Exception:
            log.exception("refresh books")

    def _ai_installed(self):
        a = self.mgr.ai
        a.backend, a.tried = None, set()
        a.state = "off"; a.start()

    def _embed_installed(self):
        e = self.mgr.embed
        e.stop()
        e.state = "off"
        e.start()

    def _routes_installed(self):
        empty = paths.data_path(paths.settings()["places_db"]) + ".empty"
        if os.path.exists(empty) and os.path.getsize(paths.data_path(paths.settings()["places_db"])) > 100000:
            os.remove(empty)
        self.mgr.routes.restart()

    # ------------------------------------------------------------------ portable API
    def _portable_api(self):
        api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
        gw = self

        def ok(fn):
            try:
                return fn()
            except ValueError as e:
                return JSONResponse({"error": str(e)}, status_code=400)
            except httpx.HTTPError as e:
                return JSONResponse({"error": f"Couldn't reach the catalog ({e.__class__.__name__}). Are you online?"}, status_code=502)

        @api.get("/api/portable/status")
        def status():
            du = shutil.disk_usage(paths.DATA)
            return {"version": __version__, "services": [s.status() for s in gw.mgr.all],
                    "disk": {"free": du.free, "total": du.total, "fs": winsys.filesystem_type(paths.DATA)},
                    "ram": winsys.total_ram_bytes(), "books": len(library.zim_files()), "map_zim": library.map_zim(),
                    "places_ready": not os.path.exists(paths.data_path(paths.settings()["places_db"]) + ".empty"),
                    "addresses_ready": os.path.exists(paths.data_path(paths.settings()["addresses_db"])),
                    "upstream": _upstream()}

        @api.post("/api/portable/service/{name}/restart")
        def restart(name: str):
            s = gw.mgr.by_name(name)
            if not s: raise HTTPException(404)
            if s is gw.mgr.ai: s.backend, s.tried, s.use_draft = None, set(), True
            s.restart(); return s.status()

        @api.post("/api/portable/quit")
        def quit_(request: Request):
            if not secrets.compare_digest(request.headers.get("x-lantern-token", ""), gw.token):
                raise HTTPException(403)
            gw.request_quit(); return {"ok": True}

        # ---- optional Grok online mode (key stored in data/settings.json; never returned by the API)
        def online_info():
            on = sys.modules["online"]; cfg = gw.ask.ask_config()
            return {"configured": bool(on.api_key()), "mode": on.box_mode(cfg), "model": on.model(cfg),
                    "default_model": on.DEFAULT_MODEL, "settings_file": paths.SETTINGS}

        @api.get("/api/portable/online")
        def online_get():
            return online_info()

        @api.post("/api/portable/online")
        async def online_set(request: Request):
            j = await request.json()
            if not isinstance(j, dict):
                return JSONResponse({"error": "Send a JSON object."}, status_code=400)
            ch = {}
            if "api_key" in j:
                k = str(j.get("api_key") or "").strip()
                if k and (len(k) > 300 or not all(33 <= ord(c) < 127 for c in k)):
                    return JSONResponse({"error": "That doesn't look like an API key."}, status_code=400)
                ch["grok_api_key"] = k
            if "mode" in j:
                m = str(j.get("mode") or "auto")
                if m not in ("auto", "offline"):
                    return JSONResponse({"error": "mode must be auto or offline"}, status_code=400)
                ch["online_mode"] = m
            if "model" in j:
                m = str(j.get("model") or "").strip()
                if m and not all(c.isalnum() or c in "._-" for c in m) or len(m) > 64:
                    return JSONResponse({"error": "Model names use letters, digits, '.', '_' and '-'."}, status_code=400)
                ch["grok_model"] = m
            if ch:
                paths.save_settings(ch)
            return online_info()

        @api.post("/api/portable/online/test")
        async def online_test():
            on = sys.modules["online"]
            if not on.api_key():
                return {"ok": False, "error": "No API key saved."}
            if not await asyncio.get_running_loop().run_in_executor(None, lambda: on.reachable(0)):
                return {"ok": False, "error": "Can't reach the xAI API. Is this PC online?"}
            text = ""
            try:
                async for piece in on.stream_chat([{"role": "user", "content": "In five words or fewer, say that Lantern's online mode works."}], 60, gw.ask.ask_config()):
                    text += piece
            except on.OnlineError as e:
                return {"ok": False, "error": str(e)}
            return {"ok": bool(text.strip()), "reply": text.strip()[:200], "model": on.model(gw.ask.ask_config())}

        @api.get("/api/dl/catalog")
        def cat(q: str = "", lang: str = "", category: str = "", name: str = "", start: int = 0, count: int = 30):
            return ok(lambda: downloader.catalog(q, lang, category, name, start, count))

        @api.get("/api/dl/languages")
        def langs(): return ok(downloader.languages)

        @api.get("/api/dl/categories")
        def cats(): return ok(downloader.categories)

        @api.get("/api/dl/recommended")
        def rec():
            return json.load(open(os.path.join(paths.CODE, "addons.json"), encoding="utf-8")).get("recommended_zims", [])

        @api.get("/api/dl/core-library")
        def core_lib():
            return core_library.catalog(paths.ZIMS)

        @api.post("/api/dl/core-library/verify")
        def core_verify():
            packs = core_library.verify_dir(paths.ZIMS)
            return {"ok": all(p["ok"] for p in packs) and bool(packs), "packs": packs}

        @api.post("/api/dl/core-library/missing")
        def core_missing():
            return ok(gw.dl.add_missing_core)

        @api.get("/api/dl/installed")
        def inst():
            du = shutil.disk_usage(paths.DATA)
            return {"zims": downloader.installed_zims(), "free": du.free,
                    "guard": float(paths.settings().get("free_space_guard_gb", 3)) * 1024**3}

        @api.get("/api/dl/addons")
        def addons(): return downloader.addons_list()

        @api.get("/api/dl/jobs")
        def jobs(): return gw.dl.list()

        @api.post("/api/dl/zim")
        async def add_zim(request: Request):
            d = await request.json()
            if d.get("file"):
                return ok(lambda: gw.dl.add_core_zim(str(d.get("file")), replace=bool(d.get("replace"))).public())
            return ok(lambda: gw.dl.add_zim(str(d.get("meta4", "")), str(d.get("title", ""))[:200]).public())

        @api.post("/api/dl/addon/{aid}")
        def add_addon(aid: str): return ok(lambda: gw.dl.add_addon(aid).public())

        @api.post("/api/dl/jobs/{jid}/{what}")
        def act(jid: str, what: str):
            if what not in ("pause", "resume", "cancel", "dismiss"): raise HTTPException(404)
            return ok(lambda: (gw.dl.action(jid, what), {"ok": True})[1])

        @api.delete("/api/dl/zim/{fname}")
        def del_zim(fname: str):
            def go():
                if not os.path.exists(os.path.join(paths.ZIMS, os.path.basename(fname))):
                    raise ValueError("Not installed.")
                gw.mgr.kiwix.stop()          # Windows keeps open files locked
                try:
                    for i in range(20):
                        try:
                            downloader.delete_zim(fname); break
                        except PermissionError:
                            if i == 19: raise ValueError("That file is in use. Try again in a moment.")
                            time.sleep(0.25)
                finally:
                    gw.mgr.kiwix.state = "off"
                    gw.mgr.library_changed()
                return {"ok": True}
            return ok(go)

        @api.delete("/api/dl/addon/{aid}")
        def del_addon(aid: str):
            def go():
                a = next((x for x in downloader.addons_def()["addons"] if x["id"] == aid), None)
                if not a: raise ValueError("Unknown add-on.")
                svc = {"ai": gw.mgr.ai, "routes": gw.mgr.routes, "embed": gw.mgr.embed}.get(a.get("install"))
                if svc: svc.stop()
                for rel in a.get("remove", a.get("installed_if", [])):
                    p = paths.data_path(rel)
                    if os.path.isdir(p): shutil.rmtree(p)
                    elif os.path.exists(p): os.remove(p)
                if a.get("install") == "routes": ensure_dbs()
                if a.get("install") == "ai":
                    svc.backend, svc.tried, svc.use_draft = None, set(), True
                    svc.state = "off"
                    svc.start()
                elif a.get("install") == "embed":
                    svc.state = "off"
                    svc.start()
                elif svc:
                    svc.state, svc.detail = "not_installed", svc.not_installed_text()
                return {"ok": True}
            return ok(go)

        @api.post("/api/dl/rescan")
        def rescan():
            gw.mgr.library_changed(); return {"books": len(library.zim_files())}

        def model_info():
            info = models.select_ai(paths.settings(), paths.MODELS, winsys.total_ram_bytes())
            ram = winsys.total_ram_bytes()
            return {"pref": info["pref"], "tier": info["tier"], "label": info["label"],
                    "model_name": info["model_name"], "note": info["note"],
                    "strong_available": info["strong_available"],
                    "embed_name": os.path.basename(info["embed"]) if info["embed"] else "",
                    "ram_gb": round(ram / (1024 ** 3), 1) if ram else 0,
                    "ram_tier": setup.ram_tier(ram)}

        @api.get("/api/portable/models")
        def models_get():
            return model_info()

        @api.post("/api/portable/models")
        async def models_set(request: Request):
            j = await request.json()
            if not isinstance(j, dict):
                return JSONResponse({"error": "Send a JSON object."}, status_code=400)
            tier = str(j.get("model_tier") or "auto").strip().lower()
            if tier not in models.TIERS:
                return JSONResponse({"error": "model_tier must be auto, light, e4b, or 26b."}, status_code=400)
            paths.save_settings({"model_tier": tier})
            ai = gw.mgr.ai
            ai.backend, ai.tried, ai.use_draft = None, set(), True
            ai.restart()
            gw.mgr.embed.stop()
            gw.mgr.embed.state = "off"
            gw.mgr.embed.start()
            return model_info()

        def setup_snapshot():
            du = shutil.disk_usage(paths.DATA)
            s = paths.settings()
            guard = float(s.get("free_space_guard_gb", 3)) * 1024 ** 3
            return setup.snapshot(paths.MODELS, paths.ZIMS, winsys.total_ram_bytes(), du.free, guard,
                                  winsys.filesystem_type(paths.DATA), s)

        def setup_skip(skipped):
            paths.save_settings({setup.SKIP_KEY: bool(skipped)})

        def setup_start(addon_id, zim_names):
            return setup.queue_starter(gw.dl, addon_id, zim_names)

        setup.install_routes(api, setup_snapshot, setup_skip, setup_start)
        return api

    def _ai_down_message(self):
        a = self.mgr.ai
        if a.state == "not_installed":
            return a.detail or "The offline AI isn't installed. Open Downloads → Add-ons."
        if a.state == "starting":
            return "The AI is still starting. Try again in a minute."
        return f"The AI isn't running. {a.detail}".strip()

    def _online_ok(self):
        """Grok online mode can answer even when the local AI isn't installed or running."""
        try:
            return bool(sys.modules["online"].wanted("", self.ask.ask_config()))
        except Exception:
            return False

    def request_quit(self):
        pass   # replaced by the launcher

    # ------------------------------------------------------------------ ASGI entry
    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            while True:
                m = await receive()
                if m["type"] == "lifespan.startup":
                    await send({"type": "lifespan.startup.complete"})
                elif m["type"] == "lifespan.shutdown":
                    if self.client: await self.client.aclose()
                    await send({"type": "lifespan.shutdown.complete"}); return
        if scope["type"] != "http":
            return
        headers = {k.decode().lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        host = headers.get("host", "")
        if host not in (f"127.0.0.1:{self.port}", f"localhost:{self.port}"):
            return await self._plain(send, 421, "Lantern only answers on 127.0.0.1.")        # DNS-rebinding guard
        origin = headers.get("origin")
        if scope["method"] not in ("GET", "HEAD", "OPTIONS") and origin and origin not in (f"http://127.0.0.1:{self.port}", f"http://localhost:{self.port}"):
            return await self._plain(send, 403, "Cross-site request refused.")
        path = scope["path"]
        if path.startswith("/api/prep/"):
            return await self.prep.app(scope, receive, send)
        if path.startswith(("/api/portable/", "/api/dl/")):
            return await self.api(scope, receive, send)
        if path == "/api/chat/send" and scope["method"] == "POST" and self.mgr.ai.state != "running":
            return await self._json(send, 503, {"error": self._ai_down_message()})
        if path in ("/api/ask", "/api/translate") and scope["method"] == "POST" and self.mgr.ai.state != "running" and not self._online_ok():
            return await self._json(send, 503, {"error": self._ai_down_message()})
        if path == "/api/mapstyle" and not library.map_zim():
            return await self._json(send, 200, BLANK_STYLE)
        if path.startswith(("/api/", "/captive/")):
            return await self.ask.app(scope, receive, send)
        if path == "/library" or path.startswith("/library/"):
            return await self._kiwix(scope, receive, send, headers)
        return await self._static(scope, receive, send)

    async def _plain(self, send, code, text, ctype="text/plain; charset=utf-8"):
        body = text.encode()
        await send({"type": "http.response.start", "status": code,
                    "headers": [(b"content-type", ctype.encode()), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})

    async def _json(self, send, code, obj):
        await self._plain(send, code, json.dumps(obj), "application/json")

    async def _kiwix(self, scope, receive, send, headers):
        k = self.mgr.kiwix
        if k.state != "running":
            page = NO_LIBRARY.replace("@MSG@", k.detail or "The library is starting…")
            return await self._plain(send, 503 if k.state == "starting" else 200, page, "text/html; charset=utf-8")
        if self.client is None:
            self.client = httpx.AsyncClient(timeout=httpx.Timeout(60, read=300), limits=httpx.Limits(max_connections=32))
        qs = scope.get("query_string", b"").decode("latin-1")
        url = f"{k.url}{scope['path']}" + (f"?{qs}" if qs else "")
        fwd = {h: v for h, v in headers.items() if h in ("accept", "accept-language", "range", "if-none-match", "if-modified-since", "accept-encoding")}
        try:
            req = self.client.build_request(scope["method"], url, headers=fwd)
            r = await self.client.send(req, stream=True)
        except httpx.HTTPError:
            return await self._plain(send, 502, "The library isn't responding. Try again in a moment.")
        hop = {"connection", "keep-alive", "transfer-encoding", "server"}
        hdrs = [(k2.encode(), v.encode("latin-1")) for k2, v in r.headers.multi_items() if k2.lower() not in hop]
        if r.headers.get("location", "").startswith(k.url):
            hdrs = [(a, b.replace(k.url.encode(), b"")) for a, b in hdrs]
        await send({"type": "http.response.start", "status": r.status_code, "headers": hdrs})
        try:
            async for chunk in r.aiter_raw():
                await send({"type": "http.response.body", "body": chunk, "more_body": True})
        finally:
            await r.aclose()
        await send({"type": "http.response.body", "body": b""})

    async def _static(self, scope, receive, send):
        path = scope["path"]
        if path in REDIRECTS:
            resp = RedirectResponse(REDIRECTS[path], status_code=301)
            return await resp(scope, receive, send)
        if path.startswith("/california/") and path.endswith(".pdf"):
            resp = RedirectResponse("/california/", status_code=301)
            return await resp(scope, receive, send)
        if path in ("/technical", "/technical/"):
            resp = RedirectResponse("/library/", status_code=301)
            return await resp(scope, receive, send)
        if path in ("/books", "/books/", "/books/index.json") or path.startswith("/books/"):
            resp = RedirectResponse("/guides/books.html", status_code=301)
            return await resp(scope, receive, send)
        if path.startswith("/quick-reference/"):
            return await self._quick_reference(scope, receive, send)
        rel = path.lstrip("/")
        roots = [paths.PORTABLE_WEB, os.path.join(paths.UPSTREAM, "web")]
        for root in roots:
            base = os.path.realpath(root)
            for cand in ([rel, rel + ".html", os.path.join(rel, "index.html")] if rel else ["index.html"]):
                p = os.path.realpath(os.path.join(base, cand))
                if (p == base or p.startswith(base + os.sep)) and os.path.isfile(p):
                    if os.path.isdir(os.path.join(base, rel)) and rel and not path.endswith("/"):
                        resp = RedirectResponse(path + "/", status_code=301)
                    else:
                        resp = FileResponse(p, headers={"Cache-Control": "no-cache"})
                    return await resp(scope, receive, send)
        return await self._plain(send, 404, NOT_FOUND, "text/html; charset=utf-8")

    async def _quick_reference(self, scope, receive, send):
        name = os.path.basename(scope["path"])
        root = os.path.realpath(os.path.join(paths.UPSTREAM, "content", "quick-reference"))
        p = os.path.realpath(os.path.join(root, name))
        if (p == root or p.startswith(root + os.sep)) and os.path.isfile(p) and name.endswith(".html"):
            resp = FileResponse(p, headers={"Cache-Control": "no-cache"})
            return await resp(scope, receive, send)
        return await self._plain(send, 404, NOT_FOUND, "text/html; charset=utf-8")


def _upstream():
    try:
        return json.load(open(os.path.join(paths.UPSTREAM, "UPSTREAM.json"), encoding="utf-8")).get("commit", "")[:7]
    except (OSError, ValueError):
        return ""


REDIRECTS = {"/map.html": "/routes.html", "/places": "/supplies/", "/places/": "/supplies/", "/prep": "/prep/",
             "/admin": "/status.html", "/admin/": "/status.html", "/help.html": "/about.html"}
BLANK_STYLE = {"version": 8, "name": "blank", "sources": {},
               "layers": [{"id": "bg", "type": "background", "paint": {"background-color": "#e8eef2"}}]}
NO_LIBRARY = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Library · Lantern</title><link rel="stylesheet" href="/style.css"></head><body><main class="wrap" style="max-width:640px;margin:2rem auto;padding:0 1rem">
<h1>📚 Library</h1><p>@MSG@</p><p><a class="btn" href="/downloads.html">Open Downloads</a> · <a href="/">Home</a></p></main></body></html>"""
NOT_FOUND = """<!doctype html><meta charset="utf-8"><title>Not found</title><link rel="stylesheet" href="/style.css">
<main style="max-width:640px;margin:2rem auto;padding:0 1rem"><h1>Not found</h1><p><a href="/">Back to Lantern</a></p></main>"""
