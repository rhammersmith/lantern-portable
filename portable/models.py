"""Which GGUF files Lantern Portable loads.

Three RAM tiers:

* Under 6.5 GiB: Gemma 3 1B IT Q4_K_M, when that file is installed. Gemma 4 E4B and
  Gemma 4 26B-A4B are not started on these PCs (a 4 GB Windows laptop will run out of
  memory or swap to a crawl). A settings path that names some other, smaller file is
  still loaded: that is how the smoke test points at a tiny GGUF.
* 6.5 GiB up to 30 GiB: Gemma 4 E4B.
* 30 GiB and up: Gemma 4 26B-A4B when that model and its matching vision projector are
  installed, otherwise Gemma 4 E4B.

Qwen3-Embedding-0.6B is optional: with no embedding file, nothing in here is started for it.

Gemma 3 1B Q4_K_M is about 806 MB on disk and about 100 MB of KV cache at the 4096 context
Lantern already uses. Qwen3 1.7B Q4 is a stronger model on paper, but the weights plus that
same cache do not fit comfortably next to Windows and a browser on a 4 GB PC.
"""
import os, re

GB = 1024 ** 3
# A 4 GB PC reports about 4 GiB or a little less. 8 GB PCs report well above 6.5 GiB.
LIGHT_RAM_BYTES = (13 * GB) // 2
# A 32 GB machine often reports ~31 GiB to Windows. 16 GB machines stay well under this.
STRONG_RAM_BYTES = 30 * GB

TIERS = ("auto", "light", "e4b", "26b")

DEFAULT_E4B_REL = "models/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf"
DEFAULT_E4B_NAME = "gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf"
DEFAULT_LIGHT_NAME = "gemma-3-1b-it-Q4_K_M.gguf"

_E4B = re.compile(r"^gemma-4-e4b-it.*\.gguf$", re.I)
_E4B_MM = re.compile(r"^.*(mmproj.*e4b|e4b.*mmproj).*\.gguf$", re.I)
_E4B_DRAFT = re.compile(r"^mtp-gemma-4-e4b.*\.gguf$", re.I)
_B26 = re.compile(r"^gemma-4-26b-a4b-it.*\.gguf$", re.I)
_B26_MM = re.compile(r"^.*(mmproj.*26b-a4b|26b-a4b.*mmproj).*\.gguf$", re.I)
_LIGHT = re.compile(r"^gemma-3-1b-it.*\.gguf$", re.I)
_LIGHT_MM = re.compile(r"^.*(mmproj.*gemma-3-1b-it|gemma-3-1b-it.*mmproj).*\.gguf$", re.I)
_EMBED = re.compile(r"^qwen3-embedding-0\.6b.*\.gguf$", re.I)

LOW_RAM_USING_LIGHT = (
    "This PC reports under 6.5 GB of RAM, so Lantern is running Gemma 3 1B. "
    "Gemma 4 E4B stays on the drive. It needs more memory than this PC has and can run out of memory or slow to a crawl."
)
LOW_RAM_REFUSED = (
    "This PC reports under 6.5 GB of RAM, so Lantern did not start Gemma 4 E4B. "
    "It can run out of memory or slow to a crawl on a 4 GB laptop. Install Gemma 3 1B from Downloads."
)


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
        "light": _pick(names, _LIGHT, (_LIGHT_MM,)),
        "e4b": _pick(names, _E4B, (_E4B_MM, _E4B_DRAFT)),
        "e4b_mmproj": _pick(names, _E4B_MM),
        "e4b_draft": _pick(names, _E4B_DRAFT),
        "26b": _pick(names, _B26, (_B26_MM,)),
        "26b_mmproj": _pick(names, _B26_MM),
        "embed": _pick(names, _EMBED),
    }


def low_ram(ram_bytes):
    """True when this PC is under 6.5 GiB. Unknown RAM (0) is not treated as a 4 GB laptop."""
    return bool(ram_bytes) and ram_bytes < LIGHT_RAM_BYTES


def strong_ok(found, ram_bytes):
    return bool(found.get("26b") and found.get("26b_mmproj") and (ram_bytes or 0) >= STRONG_RAM_BYTES)


def _join(models_dir, name):
    return os.path.join(models_dir, name) if name else ""


def _is_26b_choice(info):
    name = os.path.basename(info.get("model") or "")
    return info.get("tier") == "26b" or bool(_B26.match(name))


def _is_e4b_choice(info):
    name = os.path.basename(info.get("model") or "")
    if info.get("tier") == "e4b":
        return True
    if _E4B_MM.match(name) or _E4B_DRAFT.match(name):
        return False
    return bool(_E4B.match(name))


def _light_choice(models_dir, found, embed, pref, note, strong):
    return {
        "tier": "light",
        "model": _join(models_dir, found["light"]),
        "mmproj": "",
        "draft": "",
        "embed": embed,
        "model_name": found["light"],
        "label": "Gemma 3 1B",
        "note": note,
        "strong_available": strong,
        "found": found,
        "pref": pref,
    }


def _refused_large(models_dir, found, embed, pref, note, strong):
    """Point at the lightweight filename so a Gemma 4 file that is present is not launched."""
    return {
        "tier": "",
        "model": _join(models_dir, DEFAULT_LIGHT_NAME),
        "mmproj": "",
        "draft": "",
        "embed": embed,
        "model_name": DEFAULT_LIGHT_NAME,
        "label": "Gemma 3 1B",
        "note": note,
        "strong_available": strong,
        "found": found,
        "pref": pref,
    }


def _use_light_instead(models_dir, found, embed, pref, strong, saw_larger):
    if found.get("light"):
        if saw_larger:
            note = LOW_RAM_USING_LIGHT
        elif pref in ("e4b", "26b"):
            note = ("This PC reports under 6.5 GB of RAM, so Lantern is using Gemma 3 1B. "
                    "A larger Gemma 4 choice was not started, because it can run out of memory or slow to a crawl on this PC.")
        else:
            note = "This PC reports under 6.5 GB of RAM, so Lantern is using Gemma 3 1B."
        return _light_choice(models_dir, found, embed, pref, note, strong)
    return _refused_large(models_dir, found, embed, pref, LOW_RAM_REFUSED, strong)


def _ram_guard(info, models_dir, ram_bytes, found):
    """Never hand llama-server a model this PC cannot hold.

    A saved "26b" choice, or a settings path that names the 26B file, does not override the
    30 GiB guard. Under 6.5 GiB, an "e4b" or "26b" choice does not override the lightweight
    guard either. A custom file that is not one of those tiers is left alone.
    """
    embed = info.get("embed") or ""
    pref = info.get("pref")
    strong = info.get("strong_available", False)
    low = low_ram(ram_bytes)
    if _is_26b_choice(info) and (ram_bytes or 0) < STRONG_RAM_BYTES:
        if low:
            return _use_light_instead(models_dir, found, embed, pref, strong, True)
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
    if low and _is_e4b_choice(info):
        return _use_light_instead(models_dir, found, embed, pref, strong, True)
    return info


def _existing(models_dir, rel_or_abs):
    if not rel_or_abs:
        return ""
    if os.path.isabs(rel_or_abs):
        return rel_or_abs if os.path.isfile(rel_or_abs) else ""
    path = os.path.join(models_dir, os.path.basename(str(rel_or_abs).replace("\\", "/")))
    return path if os.path.isfile(path) else ""


def select_ai(settings, models_dir, ram_bytes, default_model=DEFAULT_E4B_REL):
    """Pick the chat model, its projector, its draft model, and an optional embedding file.

    settings["model_tier"] is "auto" (default), "light", "e4b", or "26b".
    A settings model path that names some other file on disk is used as a custom model when the tier is auto.
    Returned paths are absolute. "embed" is "" when no Qwen3-Embedding file is present.
    """
    settings = settings or {}
    found = discover(models_dir)
    pref = str(settings.get("model_tier") or "auto").strip().lower()
    if pref not in TIERS:
        pref = "auto"
    configured = str(settings.get("model") or "")
    base = os.path.basename(configured.replace("\\", "/"))
    known = {found["light"], found["e4b"], found["26b"], os.path.basename(str(default_model).replace("\\", "/"))} - {""}
    custom = ""
    if base and base not in known:
        cand = os.path.join(models_dir, base)
        if os.path.isfile(cand):
            custom = cand
    if os.path.isabs(configured) and os.path.isfile(configured) and os.path.basename(configured) not in known:
        custom = configured
    configured_missing = bool(base and base not in known and not custom)
    strong = strong_ok(found, ram_bytes)
    low = low_ram(ram_bytes)
    embed = _join(models_dir, found["embed"])
    note = ""

    def pack(tier, model, mm, draft, label, pack_note):
        return _ram_guard({
            "tier": tier,
            "model": model,
            "mmproj": mm,
            "draft": draft,
            "embed": embed,
            "model_name": os.path.basename(model) if model else "",
            "label": label,
            "note": pack_note,
            "strong_available": strong,
            "found": found,
            "pref": pref,
        }, models_dir, ram_bytes, found)

    if custom and pref == "auto":
        return pack(
            "custom", custom,
            _existing(models_dir, settings.get("mmproj") or ""),
            _existing(models_dir, settings.get("draft") or ""),
            os.path.basename(custom), "")

    if pref == "light" and found["light"]:
        light_note = "This PC reports under 6.5 GB of RAM, so Lantern is using Gemma 3 1B." if low else ""
        return pack("light", _join(models_dir, found["light"]), "", "", "Gemma 3 1B", light_note)
    if pref == "26b" and strong:
        return pack("26b", _join(models_dir, found["26b"]), _join(models_dir, found["26b_mmproj"]), "", "Gemma 4 26B-A4B", "")
    if pref == "e4b" and found["e4b"] and not low:
        return pack("e4b", _join(models_dir, found["e4b"]), _join(models_dir, found["e4b_mmproj"]),
                    _join(models_dir, found["e4b_draft"]), "Gemma 4 E4B", "")
    if pref == "auto" and strong:
        return pack("26b", _join(models_dir, found["26b"]), _join(models_dir, found["26b_mmproj"]), "", "Gemma 4 26B-A4B",
                    "Using Gemma 4 26B-A4B. This PC reports at least 32 GB of RAM and the model is on the drive.")

    # Under 6.5 GiB, do not start Gemma 4. An explicit E4B or 26B choice is guarded the same way.
    if low and pref in TIERS:
        return _use_light_instead(models_dir, found, embed, pref, strong, bool(found["e4b"] or found["26b"]))

    if found["e4b"]:
        if found["26b"] and (ram_bytes or 0) < STRONG_RAM_BYTES:
            note = ("This PC reports under 32 GB of RAM, so Lantern is running Gemma 4 E4B. "
                    "Gemma 4 26B-A4B stays on the drive and is used only on a PC with enough RAM.")
        elif found["26b"] and not found["26b_mmproj"]:
            note = "Gemma 4 26B-A4B is on the drive but its matching mmproj file is missing, so Lantern is staying on Gemma 4 E4B."
        elif configured_missing:
            note = f"{base} isn't on this drive, so Lantern is using Gemma 4 E4B."
        elif pref == "light":
            note = "Gemma 3 1B isn't on this drive, so Lantern is using Gemma 4 E4B."
        return pack("e4b", _join(models_dir, found["e4b"]), _join(models_dir, found["e4b_mmproj"]),
                    _join(models_dir, found["e4b_draft"]), "Gemma 4 E4B", note)

    if found["light"]:
        return pack("light", _join(models_dir, found["light"]), "", "", "Gemma 3 1B",
                    "Gemma 4 E4B isn't on this drive, so Lantern is using Gemma 3 1B.")

    if found["26b"] and not strong:
        if (ram_bytes or 0) < STRONG_RAM_BYTES:
            note = ("This PC reports under 32 GB of RAM, so Lantern did not start Gemma 4 26B-A4B. "
                    "Install Gemma 4 E4B from Downloads, or use a PC with 32 GB of RAM.")
        elif not found["26b_mmproj"]:
            note = "Gemma 4 26B-A4B is on this drive but its matching mmproj file is missing, so Lantern did not load it."

    fallback = base or os.path.basename(str(default_model).replace("\\", "/"))
    mm_name = os.path.basename(str(settings.get("mmproj") or "").replace("\\", "/"))
    draft_name = os.path.basename(str(settings.get("draft") or "").replace("\\", "/"))
    return pack("", _join(models_dir, fallback), _join(models_dir, mm_name), _join(models_dir, draft_name),
                "Gemma 4 E4B", note)
