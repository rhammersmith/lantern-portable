"""First-run setup: detect an empty drive and recommend a starter download for this PC's RAM.

Starter books are the native core library (lantern_core_library.json). When those ZIMs are already
in data/zims, the guide keeps the library marked ready and offers the AI model only.
"""
import os

from fastapi import Request
from fastapi.responses import JSONResponse

from . import core_library, downloader
from .models import GB, LIGHT_RAM_BYTES, STRONG_RAM_BYTES

SKIP_KEY = "setup_skipped"


def ram_tier(ram_bytes):
    """'light' under 6.5 GiB, 'strong' at 30 GiB and up, 'mid' in between, 'unknown' when RAM can't be read."""
    ram = ram_bytes or 0
    if ram <= 0:
        return "unknown"
    if ram < LIGHT_RAM_BYTES:
        return "light"
    if ram >= STRONG_RAM_BYTES:
        return "strong"
    return "mid"


def _named_files(directory, suffix):
    try:
        names = os.listdir(directory)
    except OSError:
        return []
    out = []
    for name in names:
        if not name.lower().endswith(suffix):
            continue
        path = os.path.join(directory, name)
        try:
            if os.path.isfile(path) and os.path.getsize(path) > 0:
                out.append(name)
        except OSError:
            continue
    return out


def has_model(models_dir):
    return bool(_named_files(models_dir, ".gguf"))


def has_library(zims_dir):
    return bool(_named_files(zims_dir, ".zim"))


def core_zims():
    return [{
        "name": z["filename"],
        "why": z["title"],
        "title": z["title"],
        "category": z["category"],
        "size": z["size"],
    } for z in core_library.packs()]


def core_zim_names():
    return [z["name"] for z in core_zims() if z.get("name")]


def _core_rows(zims_dir):
    rows = []
    for z in core_library.packs():
        rows.append({
            "name": z["filename"],
            "why": z["title"],
            "title": z["title"],
            "category": z["category"],
            "size": z["size"],
            "installed": core_library.is_installed(zims_dir, z),
        })
    return rows


def _gb_text(n_bytes):
    if not n_bytes:
        return "0"
    gb = n_bytes / GB
    if gb >= 10:
        return str(int(round(gb)))
    text = f"{gb:.1f}"
    return text[:-2] if text.endswith(".0") else text


def explain_ram(tier, ram_bytes):
    gb = _gb_text(ram_bytes)
    if tier == "light":
        return (f"This PC has about {gb} GB of RAM. That is under 6.5 GB, so Gemma 4 E4B does not fit: "
                "on a 4 GB laptop it can run out of memory or slow to a crawl. "
                "Gemma 3 1B is the model for this computer. It is about 800 MB, answers questions offline, "
                "and leaves room for Windows and the browser. It is text only. Photo questions need Gemma 4 E4B on a PC with more RAM.")
    if tier == "strong":
        return (f"This PC has about {gb} GB of RAM. Gemma 4 E4B is the starter model. "
                "This computer can also run the optional Gemma 4 26B-A4B add-on once that model is installed "
                "(Downloads → Add-ons, about 18 GB).")
    if tier == "mid":
        return (f"This PC has about {gb} GB of RAM. Gemma 4 E4B is the model for this computer. "
                "8 GB is the minimum for that model, and 16 GB is more comfortable.")
    return ("Lantern couldn't read this PC's RAM. Gemma 4 E4B is the usual starter model. "
            "If this is a 4 GB laptop, choose Gemma 3 1B in Downloads instead. "
            "Gemma 4 E4B can run out of memory or slow to a crawl on a PC that small.")


def explain_disk(free_bytes, guard_bytes, fs):
    # Free space uses decimal GB, the same figure as Downloads and Status (bytes / 1e9).
    # The reserve is the round GiB setting those pages already show.
    free = f"{(free_bytes or 0) / 1e9:.1f}"
    guard = int(round((guard_bytes or 0) / GB))
    kind = fs or "an unknown filesystem"
    text = f"This drive has about {free} GB free ({kind}). Lantern keeps {guard} GB free."
    if (fs or "").upper() in ("FAT32", "FAT", "VFAT", "MSDOS"):
        text += " This drive is FAT32, which cannot hold a file over 4 GB. Reformat as exFAT before downloading a file that large."
    return text


def recommended_addon_id(tier):
    if tier == "light":
        return "ai-gemma3-1b"
    return "ai-gemma4-e4b"


def _addon(addon_id):
    for a in downloader.addons_def().get("addons") or []:
        if a.get("id") == addon_id:
            return a
    return None


def _addon_on_disk(addon, models_dir):
    checks = addon.get("installed_if") or []
    if not checks:
        return False
    for rel in checks:
        path = os.path.join(models_dir, os.path.basename(str(rel).replace("\\", "/")))
        if not os.path.isfile(path) or os.path.getsize(path) <= 0:
            return False
    return True


def _model_fits(addon, free_bytes, guard_bytes, fs):
    need = int(addon.get("size_hint") or 0)
    if free_bytes - need < guard_bytes:
        return False
    if (fs or "").upper() in ("FAT32", "FAT", "VFAT", "MSDOS"):
        for f in addon.get("files") or []:
            if int(f.get("size") or 0) > downloader.FAT32_MAX:
                return False
    return True


def wants_guide(has_gguf, has_zim, skipped, core_ready=False):
    """The guide stays up until this drive has an AI model, or the user skips it.

    A complete core library still leaves the model to download, so the guide stays.
    Any other book on the drive ends it: copying one ZIM in yourself is enough.
    """
    if has_gguf or skipped:
        return False
    if core_ready:
        return True
    if has_zim:
        return False
    return True


def snapshot(models_dir, zims_dir, ram_bytes, free_bytes, guard_bytes, fs, settings):
    """What the home page needs to draw the first-run guide. No network."""
    settings = settings or {}
    tier = ram_tier(ram_bytes)
    gguf = has_model(models_dir)
    zim = has_library(zims_dir)
    rows = _core_rows(zims_dir)
    ready = bool(rows) and all(z["installed"] for z in rows)
    skipped = bool(settings.get(SKIP_KEY))
    addon_id = recommended_addon_id(tier)
    addon = _addon(addon_id) or {}
    fits = bool(addon) and _model_fits(addon, free_bytes or 0, guard_bytes or 0, fs)
    space_note = ""
    if addon and not fits:
        space_note = ("The recommended model needs more free space than this drive has after Lantern's reserve. "
                      "Free some space, or copy the files on yourself and choose Skip.")
    public_addon = {
        "id": addon_id,
        "title": addon.get("title") or addon_id,
        "summary": addon.get("summary") or "",
        "size_hint": int(addon.get("size_hint") or 0),
        "license": addon.get("license") or "",
        "installed": _addon_on_disk(addon, models_dir) if addon else False,
        "fits": fits,
    }
    return {
        "show": wants_guide(gguf, zim, skipped, ready),
        "skipped": skipped,
        "can_reopen": bool(skipped and not gguf and (not zim or ready)),
        "has_model": gguf,
        "has_library": zim,
        "core_library_ready": ready,
        "core_library_installed": sum(1 for z in rows if z["installed"]),
        "core_library_total": len(rows),
        "ram_bytes": int(ram_bytes or 0),
        "ram_gb": round((ram_bytes or 0) / GB, 1),
        "ram_tier": tier,
        "free_bytes": int(free_bytes or 0),
        "guard_bytes": int(guard_bytes or 0),
        "fs": fs or "",
        "explain": explain_ram(tier, ram_bytes or 0),
        "disk_explain": explain_disk(free_bytes or 0, guard_bytes or 0, fs),
        "space_note": space_note,
        "recommended_addon": public_addon,
        "core_zims": rows,
    }


def queue_starter(dl, addon_id, zim_names):
    """Queue the chosen AI add-on and core-library packs. Unknown pack names are refused.

    A pack that is already on the drive is skipped. One pack failing does not cancel the model download.
    """
    addon_id = str(addon_id or "").strip()
    names = [str(n) for n in (zim_names or [])]
    allowed = set(core_zim_names())
    if any(n not in allowed for n in names):
        raise ValueError("That isn't one of the starter books.")
    if not addon_id and not names:
        raise ValueError("Nothing selected.")
    if addon_id:
        addon = _addon(addon_id)
        if not addon:
            raise ValueError("Unknown add-on.")
        if addon.get("install") != "ai":
            raise ValueError("The starter model has to be an AI add-on.")
    queued, errors = [], []
    if addon_id:
        try:
            queued.append(dl.add_addon(addon_id).public())
        except ValueError as e:
            errors.append({"id": addon_id, "error": str(e)})
    for name in names:
        try:
            queued.append(dl.add_core_zim(name).public())
        except ValueError as e:
            if str(e) == "That book is already installed.":
                continue
            errors.append({"name": name, "error": str(e)})
        except Exception:
            errors.append({"name": name, "error": "Couldn't queue that book."})
    return {"queued": queued, "errors": errors}


def install_routes(api, get_snapshot, set_skipped, start_downloads):
    """HTTP routes for the first-run guide. Gateway and the tests both use this."""

    @api.get("/api/portable/setup")
    def setup_get():
        return get_snapshot()

    @api.post("/api/portable/setup/skip")
    async def setup_skip(request: Request):
        skipped = True
        if (request.headers.get("content-type") or "").startswith("application/json"):
            try:
                j = await request.json()
            except Exception:
                j = None
            if isinstance(j, dict) and "skipped" in j:
                skipped = bool(j["skipped"])
        set_skipped(bool(skipped))
        return get_snapshot()

    @api.post("/api/portable/setup/start")
    async def setup_start(request: Request):
        try:
            j = await request.json()
        except Exception:
            j = None
        if not isinstance(j, dict):
            return JSONResponse({"error": "Send a JSON object."}, status_code=400)
        zims = j.get("zims") if "zims" in j else []
        if zims is None:
            zims = []
        if not isinstance(zims, list) or any(not isinstance(z, str) for z in zims):
            return JSONResponse({"error": "zims must be a list of book names."}, status_code=400)
        try:
            return start_downloads(str(j.get("addon_id") or ""), zims)
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=400)
