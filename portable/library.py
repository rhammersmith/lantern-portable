"""data/library.xml for kiwix-serve, rebuilt from whatever .zim files are in data/zims (the drive letter can change
between computers, so it is regenerated at every start and after every download)."""
import glob, logging, os, subprocess, threading, time

from . import paths, winsys

log = logging.getLogger("lantern.library")
EMPTY = '<?xml version="1.0" encoding="UTF-8" ?>\n<library version="20110515">\n</library>\n'
_lock = threading.Lock()


def zim_files():
    return sorted(p for p in glob.glob(os.path.join(paths.ZIMS, "*.zim")) if os.path.getsize(p) > 0)


def kiwix_manage():
    return paths.runtime_exe("kiwix", "kiwix-manage")


def rebuild():
    """Write a fresh library.xml. Returns the number of books."""
    with _lock:
        zims = zim_files()
        tmp = paths.LIBRARY_XML + ".new"
        if os.path.exists(tmp):
            os.remove(tmp)
        n = 0
        if zims and os.path.exists(kiwix_manage()):
            for z in zims:   # one at a time so a single damaged file can't drop the others
                r = subprocess.run([kiwix_manage(), tmp, "add", z], capture_output=True, text=True,
                                   creationflags=winsys.NO_WINDOW, timeout=300)
                if r.returncode == 0:
                    n += 1
                else:
                    log.warning("kiwix-manage could not add %s: %s", os.path.basename(z), (r.stderr or r.stdout).strip()[:300])
        if not n or not os.path.exists(tmp):
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(EMPTY)
            n = 0
        for i in range(20):
            try:
                os.replace(tmp, paths.LIBRARY_XML); break
            except PermissionError:      # Windows: kiwix-serve is reading it right now
                if i == 19: raise
                time.sleep(0.25)
        log.info("library.xml: %d book(s)", n)
        return n


def ensure_exists():
    if not os.path.exists(paths.LIBRARY_XML):
        with open(paths.LIBRARY_XML, "w", encoding="utf-8") as f:
            f.write(EMPTY)


def map_zim():
    """Name (file name without .zim) of an installed OpenStreetMap tiles ZIM, for the Routes page map."""
    maps = [os.path.basename(z)[:-4] for z in zim_files() if os.path.basename(z).startswith("maps_")]
    pref = [m for m in maps if "california" in m] + [m for m in maps if "united-states" in m] + \
           [m for m in maps if "north-america" in m] + maps
    return pref[0] if pref else ""
