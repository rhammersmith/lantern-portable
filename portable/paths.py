"""Where everything lives. All paths are relative to the folder that holds Lantern.exe or Lantern.app; nothing is written outside it."""
import json, os, sys

IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"
EXE = ".exe" if IS_WIN else ""


def platform_id():
    """Runtime set for this process: win64, macos-arm64, or a generic name on other Unix hosts."""
    if IS_WIN:
        return "win64"
    if IS_MAC:
        return "macos-arm64"
    return "linux"


def _frozen_base(executable):
    """Folder that holds the portable layout. A frozen Lantern.app lives one level above the .app bundle."""
    exe = os.path.abspath(executable)
    cur = exe
    while True:
        if cur.endswith(".app"):
            return os.path.dirname(cur)
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return os.path.dirname(exe)


def base_dir():
    env = os.environ.get("LANTERN_HOME")
    if env:
        return os.path.abspath(env)
    if getattr(sys, "frozen", False):
        return _frozen_base(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def code_dir():
    """Bundled read-only files (upstream/, portable/web, addons.json). In the frozen app that is app/ or the .app Resources."""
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
    "ai_backend": "auto",         # auto | cpu | vulkan | metal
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


def _with_exe(p):
    return p + EXE if not p.endswith((".exe", ".jar")) else p


def runtime_candidates(*parts):
    """Possible locations for a runtime file, most specific first.

    Windows keeps the historical layout (runtime/kiwix, runtime/llama/cpu, runtime/jre) so unzipping a
    new build over v0.4.1 or v0.4.2 still finds the helpers. runtime/win64/ is accepted as well.
    macOS helpers live under runtime/macos-arm64/. GraphHopper's jar is shared at runtime/graphhopper/.
    """
    rel = os.path.join(*parts) if parts else ""
    plat = platform_id()
    out = []
    if parts and parts[0] == "graphhopper":
        out.append(os.path.join(RUNTIME, rel))
        return out
    if plat == "macos-arm64":
        out.append(os.path.join(RUNTIME, "macos-arm64", rel))
        if parts[:2] == ("jre", "bin"):
            out.append(os.path.join(RUNTIME, "macos-arm64", "jre", "Contents", "Home", "bin", *parts[2:]))
        return out
    if plat == "win64":
        out.append(os.path.join(RUNTIME, rel))
        out.append(os.path.join(RUNTIME, "win64", rel))
        return out
    out.append(os.path.join(RUNTIME, rel))
    return out


def runtime_exe(*parts):
    candidates = [_with_exe(p) for p in runtime_candidates(*parts)]
    for p in candidates:
        if os.path.exists(p):
            return p
    return candidates[0] if candidates else _with_exe(os.path.join(RUNTIME, *parts))


def llama_server(backend):
    """llama-server for a backend name (cpu, vulkan, metal). macOS uses one Metal-capable binary."""
    if platform_id() == "macos-arm64":
        return runtime_exe("llama", "metal", "llama-server")
    return runtime_exe("llama", backend, "llama-server")
