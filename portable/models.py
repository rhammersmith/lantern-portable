"""Which GGUF files Lantern Portable loads.

Gemma 4 E4B stays the default. Gemma 4 26B-A4B is used only when that model and its matching
vision projector are in the models folder and the computer reports at least 30 GiB of RAM
(a 32 GB PC often reports a little less than 32). Qwen3-Embedding-0.6B is optional: with no
embedding file, nothing in here is started.
"""
import os, re

GB = 1024 ** 3
# A 32 GB machine often reports ~31 GiB to Windows. 16 GB machines stay well under this.
STRONG_RAM_BYTES = 30 * GB

DEFAULT_E4B_REL = "models/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf"
DEFAULT_E4B_NAME = "gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf"

_E4B = re.compile(r"^gemma-4-e4b-it.*\.gguf$", re.I)
_E4B_MM = re.compile(r"^.*(mmproj.*e4b|e4b.*mmproj).*\.gguf$", re.I)
_E4B_DRAFT = re.compile(r"^mtp-gemma-4-e4b.*\.gguf$", re.I)
_B26 = re.compile(r"^gemma-4-26b-a4b-it.*\.gguf$", re.I)
_B26_MM = re.compile(r"^.*(mmproj.*26b-a4b|26b-a4b.*mmproj).*\.gguf$", re.I)
_EMBED = re.compile(r"^qwen3-embedding-0\.6b.*\.gguf$", re.I)


def list_gguf(models_dir):
    try:
        names = os.listdir(models_dir)
    except OSError:
        return []
    out = []
    for name in names:
        if not name.lower().endswith(".gguf"):
            continue
        if os.path.isfile(os.path.join(models_dir, name)):
            out.append(name)
    return out


def _pick(names, rx, skip=()):
    hits = [n for n in names if rx.match(n) and not any(s.match(n) for s in skip)]

    def key(name):
        # When several quants are on the drive, prefer a Q4 file, then the shorter name.
        return (0 if re.search(r"q4", name, re.I) else 1, len(name), name.lower())

    hits.sort(key=key)
    return hits[0] if hits else ""


def discover(models_dir):
    names = list_gguf(models_dir)
    return {
        "e4b": _pick(names, _E4B, (_E4B_MM, _E4B_DRAFT)),
        "e4b_mmproj": _pick(names, _E4B_MM),
        "e4b_draft": _pick(names, _E4B_DRAFT),
        "26b": _pick(names, _B26, (_B26_MM,)),
        "26b_mmproj": _pick(names, _B26_MM),
        "embed": _pick(names, _EMBED),
    }


def strong_ok(found, ram_bytes):
    return bool(found.get("26b") and found.get("26b_mmproj") and (ram_bytes or 0) >= STRONG_RAM_BYTES)


def _join(models_dir, name):
    return os.path.join(models_dir, name) if name else ""


def _is_26b_choice(info):
    name = os.path.basename(info.get("model") or "")
    return info.get("tier") == "26b" or bool(_B26.match(name))


def _ram_guard(info, models_dir, ram_bytes, found):
    """Never hand llama-server a 26B file unless this PC reports at least 30 GiB.

    A saved "26b" choice, or a settings path that names the 26B file, does not override this.
    """
    if (ram_bytes or 0) >= STRONG_RAM_BYTES or not _is_26b_choice(info):
        return info
    embed = info.get("embed") or ""
    pref = info.get("pref")
    if found.get("e4b"):
        return {
            "tier": "e4b",
            "model": _join(models_dir, found["e4b"]),
            "mmproj": _join(models_dir, found["e4b_mmproj"]),
            "draft": _join(models_dir, found["e4b_draft"]),
            "embed": embed,
            "model_name": found["e4b"],
            "label": "Gemma 4 E4B",
            "note": ("This PC reports under 32 GB of RAM, so Lantern is running Gemma 4 E4B. "
                     "Gemma 4 26B-A4B stays on the drive and is used only on a PC with enough RAM."),
            "strong_available": False,
            "found": found,
            "pref": pref,
        }
    return {
        "tier": "",
        "model": _join(models_dir, DEFAULT_E4B_NAME),
        "mmproj": "",
        "draft": "",
        "embed": embed,
        "model_name": DEFAULT_E4B_NAME,
        "label": "Gemma 4 E4B",
        "note": ("This PC reports under 32 GB of RAM, so Lantern did not start Gemma 4 26B-A4B. "
                 "Install Gemma 4 E4B from Downloads, or use a PC with 32 GB of RAM."),
        "strong_available": False,
        "found": found,
        "pref": pref,
    }


def _existing(models_dir, rel_or_abs):
    if not rel_or_abs:
        return ""
    if os.path.isabs(rel_or_abs):
        return rel_or_abs if os.path.isfile(rel_or_abs) else ""
    path = os.path.join(models_dir, os.path.basename(str(rel_or_abs).replace("\\", "/")))
    return path if os.path.isfile(path) else ""


def select_ai(settings, models_dir, ram_bytes, default_model=DEFAULT_E4B_REL):
    """Pick the chat model, its projector, its draft model, and an optional embedding file.

    settings["model_tier"] is "auto" (default), "e4b", or "26b".
    A settings model path that names some other file on disk is used as a custom model when the tier is auto.
    Returned paths are absolute. "embed" is "" when no Qwen3-Embedding file is present.
    """
    settings = settings or {}
    found = discover(models_dir)
    pref = str(settings.get("model_tier") or "auto").strip().lower()
    if pref not in ("auto", "e4b", "26b"):
        pref = "auto"
    configured = str(settings.get("model") or "")
    base = os.path.basename(configured.replace("\\", "/"))
    known = {found["e4b"], found["26b"], os.path.basename(str(default_model).replace("\\", "/"))} - {""}
    custom = ""
    if base and base not in known:
        cand = os.path.join(models_dir, base)
        if os.path.isfile(cand):
            custom = cand
    if os.path.isabs(configured) and os.path.isfile(configured) and os.path.basename(configured) not in known:
        custom = configured
    configured_missing = bool(base and base not in known and not custom)
    strong = strong_ok(found, ram_bytes)
    note = ""

    if custom and pref == "auto":
        return _ram_guard({
            "tier": "custom",
            "model": custom,
            "mmproj": _existing(models_dir, settings.get("mmproj") or ""),
            "draft": _existing(models_dir, settings.get("draft") or ""),
            "embed": _join(models_dir, found["embed"]),
            "model_name": os.path.basename(custom),
            "label": os.path.basename(custom),
            "note": "",
            "strong_available": strong,
            "found": found,
            "pref": pref,
        }, models_dir, ram_bytes, found)

    tier = ""
    if pref == "26b" and strong:
        tier = "26b"
    elif pref == "e4b" and found["e4b"]:
        tier = "e4b"
    elif pref == "auto" and strong:
        tier = "26b"
        note = "Using Gemma 4 26B-A4B. This PC reports at least 32 GB of RAM and the model is on the drive."
    elif found["e4b"]:
        tier = "e4b"
        if found["26b"] and (ram_bytes or 0) < STRONG_RAM_BYTES:
            note = ("This PC reports under 32 GB of RAM, so Lantern is running Gemma 4 E4B. "
                    "Gemma 4 26B-A4B stays on the drive and is used only on a PC with enough RAM.")
        elif found["26b"] and not found["26b_mmproj"]:
            note = "Gemma 4 26B-A4B is on the drive but its matching mmproj file is missing, so Lantern is staying on Gemma 4 E4B."
        elif configured_missing:
            note = f"{base} isn't on this drive, so Lantern is using Gemma 4 E4B."
    elif found["26b"] and not strong:
        if (ram_bytes or 0) < STRONG_RAM_BYTES:
            note = ("This PC reports under 32 GB of RAM, so Lantern did not start Gemma 4 26B-A4B. "
                    "Install Gemma 4 E4B from Downloads, or use a PC with 32 GB of RAM.")
        elif not found["26b_mmproj"]:
            note = "Gemma 4 26B-A4B is on this drive but its matching mmproj file is missing, so Lantern did not load it."

    if tier == "26b":
        model, mm, draft, label = found["26b"], found["26b_mmproj"], "", "Gemma 4 26B-A4B"
    elif tier == "e4b":
        model, mm, draft, label = found["e4b"], found["e4b_mmproj"], found["e4b_draft"], "Gemma 4 E4B"
    else:
        fallback = base or os.path.basename(str(default_model).replace("\\", "/"))
        mm_name = os.path.basename(str(settings.get("mmproj") or "").replace("\\", "/"))
        draft_name = os.path.basename(str(settings.get("draft") or "").replace("\\", "/"))
        return _ram_guard({
            "tier": "",
            "model": _join(models_dir, fallback),
            "mmproj": _join(models_dir, mm_name),
            "draft": _join(models_dir, draft_name),
            "embed": _join(models_dir, found["embed"]),
            "model_name": fallback,
            "label": "Gemma 4 E4B",
            "note": note,
            "strong_available": False,
            "found": found,
            "pref": pref,
        }, models_dir, ram_bytes, found)

    return _ram_guard({
        "tier": tier,
        "model": _join(models_dir, model),
        "mmproj": _join(models_dir, mm),
        "draft": _join(models_dir, draft),
        "embed": _join(models_dir, found["embed"]),
        "model_name": model,
        "label": label,
        "note": note,
        "strong_available": strong,
        "found": found,
        "pref": pref,
    }, models_dir, ram_bytes, found)
