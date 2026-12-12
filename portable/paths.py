"""Where everything lives. All paths are relative to the folder that holds Lantern.exe; nothing is written outside it."""
import json, os, sys

IS_WIN = os.name == "nt"
EXE = ".exe" if IS_WIN else ""


def base_dir():
    env = os.environ.get("LANTERN_HOME")
    if env:
        return os.path.abspath(env)
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def code_dir():
    """Bundled read-only files (upstream/, portable/web, addons.json). In the frozen app that is app/."""
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.join(base_dir(), "app"))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


BASE = base_dir()
CODE = code_dir()
RUNTIME = os.path.join(BASE, "runtime")
DATA = os.path.join(BASE, "data")
LOGS = os.path.join(BASE, "logs")
ZIMS = os.path.join(DATA, "zims")
MODELS = os.path.join(DATA, "models")
MAPS = os.path.join(DATA, "maps")
TMP = os.path.join(DATA, "tmp")
PARTS = os.path.join(DATA, "downloads")
LIBRARY_XML = os.path.join(DATA, "library.xml")
SETTINGS = os.path.join(DATA, "settings.json")
RUN_JSON = os.path.join(DATA, "run.json")
UPSTREAM = os.path.join(CODE, "upstream")
PORTABLE_WEB = os.path.join(CODE, "portable", "web")

DEFAULTS = {
    "port": 8470,                 # preferred; a free port is chosen if it is taken
    "open_browser": True,
    "ai_autostart": True,
    "ai_backend": "auto",         # auto | cpu | vulkan
    "model": "models/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf",
    "mmproj": "models/gemma-4-E4B-it-qat-mmproj-F16.gguf",
    "draft": "models/mtp-gemma-4-E4B-it.gguf",
    "model_tier": "auto",          # auto | light | e4b | 26b  (light under 6.5 GiB; 26b only at 30 GiB and up)
    "setup_skipped": False,        # first-run guide: Skip / I'm offline
    "ctx": 4096,
    "threads": 0,                 # 0 = llama.cpp default
    "graph": "maps/graph-california",
    "places_db": "maps/places.db",
    "addresses_db": "maps/addresses.db",
    "routes_heap": "1g",
    "free_space_guard_gb": 3,
}


def ensure_dirs():
    for d in (DATA, LOGS, ZIMS, MODELS, MAPS, TMP, PARTS, os.path.join(DATA, "prep"), os.path.join(DATA, "index")):
        os.makedirs(d, exist_ok=True)


def settings():
    s = dict(DEFAULTS)
    try:
        with open(SETTINGS, encoding="utf-8-sig") as f:   # -sig: Windows PowerShell 5.1 writes a BOM
            s.update(json.load(f))
    except (OSError, ValueError):
        pass
    return s


def save_settings(changes):
    cur = {}
    try:
        with open(SETTINGS, encoding="utf-8-sig") as f:
            cur = json.load(f)
    except (OSError, ValueError):
        pass
    cur.update(changes)
    tmp = SETTINGS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cur, f, indent=1)
    os.replace(tmp, SETTINGS)


def data_path(rel):
    """A settings path such as 'models/x.gguf' -> absolute path under data/."""
    if not rel:
        return ""
    return rel if os.path.isabs(rel) else os.path.join(DATA, *rel.replace("\\", "/").split("/"))


def runtime_exe(*parts):
    p = os.path.join(RUNTIME, *parts)
    return p + EXE if not p.endswith((".exe", ".jar")) else p
