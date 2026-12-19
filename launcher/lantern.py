"""Lantern.exe / Lantern.app: start the local services, open the browser, sit in the tray or menu bar, stop everything on Quit.

  Lantern.exe                 normal start (Windows tray icon)
  Lantern.app                 normal start (macOS menu-bar icon)
  --headless                  no tray icon (used by the CI smoke test); stop with Ctrl+C or POST /api/portable/quit
  --no-browser                don't open the browser
"""
import argparse, json, logging, logging.handlers, os, secrets, signal, sys, threading, time, webbrowser

# PyInstaller windowed builds have no console: give print/logging somewhere harmless to go.
if sys.stdout is None: sys.stdout = open(os.devnull, "w")
if sys.stderr is None: sys.stderr = open(os.devnull, "w")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from portable import __version__, paths, winsys  # noqa: E402


def setup_logging():
    paths.ensure_dirs()
    h = logging.handlers.RotatingFileHandler(os.path.join(paths.LOGS, "lantern.log"), maxBytes=2_000_000, backupCount=2, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger(); root.setLevel(logging.INFO); root.addHandler(h)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if sys.stderr and hasattr(sys.stderr, "isatty") and sys.stderr.isatty():
        root.addHandler(logging.StreamHandler())


def already_running():
    try:
        d = json.load(open(paths.RUN_JSON, encoding="utf-8"))
        return d.get("url")
    except (OSError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser(prog="Lantern")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--version", action="store_true")
    args = ap.parse_args()
    if args.version:
        print(__version__); return 0
    setup_logging()
    log = logging.getLogger("lantern")
    tempdir = paths.TMP
    os.environ["TMP"] = os.environ["TEMP"] = os.environ["TMPDIR"] = tempdir
    import tempfile; tempfile.tempdir = tempdir

    lock = winsys.SingleInstance(paths.BASE)
    if not lock.acquired:
        url = already_running()
        log.info("already running at %s", url)
        if url and not args.no_browser:
            webbrowser.open(url)
        return 0

    import uvicorn
    from portable import services
    from portable.gateway import Gateway

    log.info("Lantern Portable %s starting in %s (filesystem %s)", __version__, paths.BASE, winsys.filesystem_type(paths.BASE) or "?")
    mgr = services.Manager()
    token = secrets.token_urlsafe(24)
    gw = Gateway(mgr, token)
    port = services.free_port(args.port or int(paths.settings().get("port", 8470)))
    gw.port = port
    url = f"http://127.0.0.1:{port}/"
    stop = threading.Event()
    gw.request_quit = stop.set

    config = uvicorn.Config(gw, host="127.0.0.1", port=port, log_config=None, access_log=False, lifespan="on",
                            loop="asyncio", http="h11", ws="none", timeout_keep_alive=30)
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None
    threading.Thread(target=server.run, daemon=True, name="gateway").start()
    threading.Thread(target=mgr.start_all, daemon=True, name="services").start()
    for _ in range(100):
        if services.http_ok(url + "api/portable/status"):
            break
        time.sleep(0.1)
    with open(paths.RUN_JSON, "w", encoding="utf-8") as f:
        json.dump({"url": url, "pid": os.getpid(), "token": token, "started": time.time()}, f)
    log.info("ready at %s", url)
    if not args.no_browser and paths.settings().get("open_browser", True):
        webbrowser.open(url)

    def shutdown(*_):
        stop.set()
    signal.signal(signal.SIGINT, shutdown)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, shutdown)

    icon = None
    if not args.headless:
        try:
            icon = make_tray(url, mgr, stop)
        except Exception:
            log.exception("tray icon unavailable; running without it")
    if icon:
        threading.Thread(target=lambda: (stop.wait(), icon.stop()), daemon=True).start()
        threading.Thread(target=refresh_tray, args=(icon, mgr, stop), daemon=True).start()
        icon.run()          # blocks until Quit
        stop.set()
    else:
        while not stop.wait(0.5):
            pass

    log.info("stopping")
    mgr.stop_all()
    server.should_exit = True
    time.sleep(0.5)
    try: os.remove(paths.RUN_JSON)
    except OSError: pass
    lock.release()
    log.info("stopped")
    return 0


STATE_TEXT = {"running": "✓ running", "starting": "… starting", "not_installed": "– not installed", "failed": "✗ failed",
              "off": "– off", "stopped": "– stopped"}


def make_tray(url, mgr, stop):
    import pystray
    from PIL import Image
    img = Image.open(os.path.join(paths.UPSTREAM, "web", "lantern-icon.png"))

    def svc_item(s):
        return pystray.MenuItem(lambda _i, s=s: f"{s.title}: {STATE_TEXT.get(s.state, s.state)}", None, enabled=False)

    def open_dir(p):
        def _open(*_):
            if hasattr(os, "startfile"):
                os.startfile(p)
            elif sys.platform == "darwin":
                import subprocess
                subprocess.Popen(["open", p])
            else:
                webbrowser.open("file://" + p)
        return _open

    menu = pystray.Menu(
        pystray.MenuItem("Open Lantern", lambda *_: webbrowser.open(url), default=True),
        pystray.MenuItem("Downloads", lambda *_: webbrowser.open(url + "downloads.html")),
        pystray.MenuItem("Status", lambda *_: webbrowser.open(url + "status.html")),
        pystray.Menu.SEPARATOR,
        *[svc_item(s) for s in mgr.all],
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Open data folder", open_dir(paths.DATA)),
        pystray.MenuItem("Open logs folder", open_dir(paths.LOGS)),
        pystray.MenuItem("Quit Lantern", lambda icon, _i: (stop.set(), icon.stop())),
    )
    return pystray.Icon("Lantern", img, f"Lantern — {url}", menu)


def refresh_tray(icon, mgr, stop):
    last = None
    while not stop.wait(2):
        cur = tuple(s.state for s in mgr.all)
        if cur != last:
            last = cur
            try:
                icon.update_menu()
                n = sum(1 for s in cur if s == "running")
                icon.title = f"Lantern — {n} of {len(cur)} services running"
            except Exception:
                pass


if __name__ == "__main__":
    sys.exit(main())
