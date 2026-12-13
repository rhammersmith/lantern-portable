#!/usr/bin/env python3
"""Headless smoke test: start Lantern (the built exe or the dev launcher), hit every service, then quit it cleanly.

  python tools/smoke_test.py --home dist/Lantern --exe dist/Lantern/Lantern.exe [--expect-ai] [--expect-routes] [--online]

--home is the drive folder (runtime/, data/). Put a test ZIM in data/zims first. Results go to <home>/logs/smoke-test.json.
"""
import argparse, json, os, subprocess, sys, time, urllib.error, urllib.request

from smoke_checks import catalog_search_path, clip_prompt, grok_request_ok, prompt_detail

ap = argparse.ArgumentParser()
ap.add_argument("--home", required=True)
ap.add_argument("--exe")
ap.add_argument("--expect-ai", action="store_true")
ap.add_argument("--expect-routes", action="store_true")
ap.add_argument("--online", action="store_true", help="also test the Kiwix catalog and a small real download")
ap.add_argument("--route", default="42.5063,1.5218;42.5354,1.5806", help="two points inside the test graph")
ap.add_argument("--timeout", type=int, default=420)
a = ap.parse_args()
home = os.path.abspath(a.home)
run_json = os.path.join(home, "data", "run.json")
results, failed = [], []


def check(name, ok, detail=""):
    results.append({"check": name, "ok": bool(ok), "detail": str(detail)[:500]})
    print(("PASS " if ok else "FAIL ") + name + (f"  ({str(detail)[:200]})" if detail else ""), flush=True)
    if not ok:
        failed.append(name)


def req(path, data=None, method=None, headers=None, timeout=60):
    h = {"Host": HOST}
    h.update(headers or {})
    body = None
    if data is not None:
        body = json.dumps(data).encode() if not isinstance(data, bytes) else data
        h.setdefault("Content-Type", "application/json")
    r = urllib.request.Request(URL + path.lstrip("/"), body, h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def js(path, **kw):
    code, b = req(path, **kw)
    try:
        return code, json.loads(b)
    except ValueError:
        return code, {"raw": b[:200].decode("latin-1")}


if os.path.exists(run_json):
    os.remove(run_json)
cmd = [a.exe] if a.exe else [sys.executable, os.path.join(os.path.dirname(__file__), "..", "launcher", "lantern.py")]
env = dict(os.environ, LANTERN_HOME=home)
proc = subprocess.Popen(cmd + ["--headless", "--no-browser"], env=env)
t0 = time.time()
while not os.path.exists(run_json) and time.time() - t0 < 90 and proc.poll() is None:
    time.sleep(0.5)
check("launcher wrote run.json", os.path.exists(run_json), f"{time.time() - t0:.1f}s")
if not os.path.exists(run_json):
    proc.kill(); sys.exit(1)
run = json.load(open(run_json))
URL = run["url"]; HOST = URL.split("//")[1].rstrip("/")
check("gateway on 127.0.0.1", URL.startswith("http://127.0.0.1:"), URL)

# wait for services to settle
want = {"library": "running", "ai": "running" if a.expect_ai else "not_installed",
        "embed": "not_installed", "routes": "running" if a.expect_routes else "not_installed"}
deadline = time.time() + a.timeout
while time.time() < deadline:
    _, st = js("/api/portable/status")
    states = {s["name"]: s["state"] for s in st.get("services", [])}
    if all(states.get(k) == v for k, v in want.items()) or any(v == "failed" for v in states.values()):
        break
    time.sleep(2)
for s in st.get("services", []):
    check(f"service {s['name']} is {want[s['name']]}", s["state"] == want[s["name"]], f"{s['state']} {s.get('detail', '')} {s.get('backend') or ''}")

for path, needle in [("/", b"Lantern"), ("/chat.html", b"Research"), ("/ask.html", b"Ask"), ("/translate", b"Translate"), ("/routes.html", b"Routes"),
                     ("/supplies/", b"Places"), ("/prep/", b"Preparedness"), ("/guides/", b"Guides"), ("/california/", b"California"),
                     ("/downloads.html", b"Downloads"), ("/status.html", b"Status"), ("/settings.html", b"Grok"), ("/about.html", b"ODbL"),
                     ("/supplies/supplies.json", b"OpenStreetMap"), ("/library/", b"")]:
    code, b = req(path)
    check(f"page {path}", code == 200 and needle in b, f"HTTP {code}, {len(b)} bytes")

# count=-1: the catalog's first page is 10 entries, so the test ZIM is off that page
# once the 12 bundled packs are installed. Unscoped /search?pattern= is HTTP 400
# (confusion-of-tongues) when those eng packs sit beside the test ZIM's "=en".
code, b = req("/library/catalog/v2/entries?count=-1")
check("kiwix catalog lists the test ZIM", code == 200 and b"Test ZIM" in b and b.count(b"<entry>") >= 1,
      f"HTTP {code}, {b.count(b'<entry>')} entries")
search_path = catalog_search_path(b)
code, b = req(search_path)
check("kiwix full-text search answers", code in (200, 404), f"HTTP {code} {search_path}")
code, b = req("/", headers={"Host": "evil.example"})
check("foreign Host header refused", code == 421, f"HTTP {code}")
code, b = req("/api/dl/rescan", data={}, headers={"Origin": "http://evil.example"})
check("cross-site POST refused", code == 403, f"HTTP {code}")

code, d = js("/api/prep/catalog")
check("prep catalog", code == 200 and len(d.get("items", [])) > 50, f"{len(d.get('items', []))} items")
code, d = js("/api/prep/household", data={"adults": 2, "kids": 2}, method="PUT")
check("prep household save", code == 200, d)
code, d = js("/api/prep/gaps?scenario=outage_short")
check("prep gaps", code == 200 and isinstance(d, dict), str(d)[:150])
js("/api/prep/clear", data={"confirm": True}, method="POST")

code, d = js("/api/status")
check("ask app /api/status", code == 200 and d.get("library") is True, d)
code, d = js("/api/languages")
check("translate languages", code == 200, str(d)[:100])
code, d = js("/api/mapstyle")
check("map style (blank without a maps ZIM)", code == 200 and "layers" in d, str(d)[:100])
code, d = js("/api/places?q=hospital")
check("place search answers", code == 200 and isinstance(d, list), str(d)[:100])

boundary = "----lanternsmoke"
form = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"question\"\r\n\r\nHow do I purify water?\r\n--{boundary}--\r\n").encode()
code, b = req("/api/ask", data=form, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, timeout=600)
if a.expect_ai:
    check("Ask streams an answer", code == 200 and b"data: " in b and (b'"token"' in b or b'"done"' in b), b[-300:])
else:
    check("Ask says the AI isn't installed", code == 503 and b"isn't installed" in b, b[:200])

# ---------------------------------------------------------------- optional Grok online mode (mocked xAI endpoint)
import http.server, threading


class MockXAI(http.server.BaseHTTPRequestHandler):
    mode, seen = "ok", []

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        user = body.get("messages", [{}])[-1].get("content")
        MockXAI.seen.append({"path": self.path, "auth": self.headers.get("Authorization"), "model": body.get("model"),
                             "user": clip_prompt(user)})
        if MockXAI.mode == "fail":
            self.send_response(500); self.end_headers(); self.wfile.write(b'{"error": "mock failure"}'); return
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
        for w in ("Mock ", "Grok ", "answer [1]."):
            self.wfile.write(b"data: " + json.dumps({"choices": [{"delta": {"content": w}}]}).encode() + b"\n\n")
        self.wfile.write(b"data: [DONE]\n\n")


def ask_events(q, engine=None):
    parts = [("question", q)] + ([("engine", engine)] if engine else [])
    form = "".join(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n" for k, v in parts) + f"--{boundary}--\r\n"
    code, b = req("/api/ask", data=form.encode(), headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, timeout=600)
    evs = []
    for line in b.decode("utf-8", "replace").split("\n"):
        if line.startswith("data: "):
            try: evs.append(json.loads(line[6:]))
            except ValueError: pass
    text = "".join(e.get("text", "") for e in evs if e.get("type") == "token")
    engines = [e.get("engine") for e in evs if e.get("type") == "engine"]
    return code, evs, text, engines


code, d = js("/api/online")
check("online mode is off with no key (offline only)", code == 200 and d.get("configured") is False, d)
mock = http.server.ThreadingHTTPServer(("127.0.0.1", 0), MockXAI)
threading.Thread(target=mock.serve_forever, daemon=True).start()
code, d = js("/api/portable/online", data={"api_key": "test-key-not-real", "model": "grok-test", "mode": "auto"})
check("save a Grok key in Settings (key never echoed)", code == 200 and d.get("configured") is True and "test-key" not in json.dumps(d), d)
sfile = os.path.join(home, "data", "settings.json")
sj = json.load(open(sfile, encoding="utf-8-sig"))
check("key stored in data/settings.json", sj.get("grok_api_key") == "test-key-not-real", sorted(sj))
sj["grok_base_url"] = f"http://127.0.0.1:{mock.server_address[1]}/v1"     # point online mode at the mock
json.dump(sj, open(sfile, "w", encoding="utf-8"), indent=1)
time.sleep(1.1)   # settings are re-read when the file's mtime changes
code, evs, text, engines = ask_events("How do I purify water?")
check("Ask answered by (mocked) Grok, labeled online", code == 200 and engines[:1] == ["grok"] and "Mock Grok answer" in text, f"{code} {engines} {text[:80]} {evs[-1:]}")
last = MockXAI.seen[-1] if MockXAI.seen else {}
check("Grok request carries key, model, library excerpts and the question",
      grok_request_ok(last), prompt_detail(last))
n = len(MockXAI.seen)
code, evs, text, engines = ask_events("How do I purify water?", engine="offline")
check("Offline-only request never contacts Grok", len(MockXAI.seen) == n and "grok" not in engines
      and (engines == ["gemma"] if a.expect_ai else True), f"{engines} calls {len(MockXAI.seen) - n}")
MockXAI.mode = "fail"
code, evs, text, engines = ask_events("How do I purify water?")
fell = any(e.get("type") == "fallback" for e in evs)
if a.expect_ai:
    # the tiny CI test model may not fit the whole prompt, so only require that the local model took over
    check("Grok error falls back to the offline AI", fell and engines[-1:] == ["gemma"] and "Mock" not in text, f"{engines} {text[:80]}")
else:
    check("Grok error falls back to the offline AI (none installed here, so an error)", fell and any(e.get("type") == "error" for e in evs), [e.get("type") for e in evs][-4:])
MockXAI.mode = "ok"
code, b = req("/api/translate", data={"text": "Boil water for one minute.", "source": "en", "target": "es"}, timeout=300)
check("Translate via (mocked) Grok", code == 200 and b'"engine": "grok"' in b, b[-200:])
code, d = js("/api/portable/online", data={"api_key": ""})
sj = json.load(open(sfile, encoding="utf-8-sig")); sj.pop("grok_base_url", None); json.dump(sj, open(sfile, "w", encoding="utf-8"), indent=1)
code2, d2 = js("/api/online")
check("remove the key: back to offline only", d.get("configured") is False and d2.get("configured") is False, d2)
mock.shutdown()

if a.expect_routes:
    p1, p2 = a.route.split(";")
    code, d = js(f"/api/route?a={p1}&b={p2}&profile=car")
    check("route (car)", code == 200 and d.get("miles", 0) > 0, str(d)[:150])
    code, d = js(f"/api/route?a={p1}&b={p2}&profile=foot")
    check("route (foot)", code == 200 and d.get("miles", 0) > 0, str(d)[:150])

if a.online:
    code, d = js("/api/dl/catalog?q=water&count=3")
    check("Kiwix OPDS catalog search", code == 200 and d.get("total", 0) > 0, f"{d.get('total')} results")
    code, d = js("/api/dl/catalog?name=zimgit-knots_en")
    items = d.get("items", [])
    if items:
        it = min(items, key=lambda x: x["size"])
        code, j = js("/api/dl/zim", data={"meta4": it["meta4"], "title": it["title"]})
        check("queue a ZIM download", code == 200, j)
        jid = j.get("id")
        time.sleep(0.5); js(f"/api/dl/jobs/{jid}/pause", data={})
        # A download already in flight reports "pausing" until the worker stops. Resume only
        # applies once that lands. A fast mirror can finish the file before the pause lands.
        pause_by = time.time() + 45
        st_ = []
        while time.time() < pause_by:
            time.sleep(1)
            _, jobs = js("/api/dl/jobs")
            st_ = [x["state"] for x in jobs if x["id"] == jid]
            if st_ in (["paused"], ["done"], ["error"], ["cancelled"]):
                break
        check("pause", st_ in (["paused"], ["done"]), st_ + (["finished before the pause"] if st_ == ["done"] else []))
        if st_ == ["paused"]:
            js(f"/api/dl/jobs/{jid}/resume", data={})
        end = time.time() + 600
        jj = {"state": st_[0] if st_ else ""}
        if st_ in (["paused"], ["done"]):
            while time.time() < end:
                _, jobs = js("/api/dl/jobs"); jj = next(x for x in jobs if x["id"] == jid)
                if jj["state"] in ("done", "error"): break
                time.sleep(2)
        check("download resumed, verified (sha256) and installed", jj.get("state") == "done", jj)
        _, st = js("/api/portable/status")
        check("library now has the new book", st.get("books", 0) >= 2, st.get("books"))
        code, b = req(f"/api/dl/zim/{it['file']}", method="DELETE")
        check("delete the test download", code == 200, code)

code, d = js("/api/portable/quit", data={}, headers={"X-Lantern-Token": run["token"]})
check("quit accepted", code == 200, d)
try:
    proc.wait(60); check("launcher exited", True, f"code {proc.returncode}")
except subprocess.TimeoutExpired:
    proc.kill(); check("launcher exited", False, "still running after 60s")
ports = [s.get("port") for s in st.get("services", []) if s.get("port")]
import socket
still = []
for p in ports:
    s = socket.socket(); s.settimeout(1)
    if s.connect_ex(("127.0.0.1", p)) == 0: still.append(p)
    s.close()
check("all helper services stopped", not still, still)
os.makedirs(os.path.join(home, "logs"), exist_ok=True)
json.dump({"passed": len(results) - len(failed), "failed": failed, "results": results}, open(os.path.join(home, "logs", "smoke-test.json"), "w"), indent=1)
print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
sys.exit(1 if failed else 0)
