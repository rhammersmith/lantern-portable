# Keeping in sync with Lantern

[Lantern](https://github.com/rhammersmith/Lantern) is the source of truth for the parts the two editions share: the
Ask/Translate app (`ask/app.py`, `retrieve.py`, `addrsearch.py`), Preparedness Coach (`prep/`), the web pages (`web/`,
`california/`), the quick-reference documents, and the OSM build scripts for places and addresses.

Those files are **vendored** into `upstream/` by `scripts/sync_from_lantern.py`. Never edit `upstream/` by hand.

```
git -C ../Lantern pull
python scripts/sync_from_lantern.py ../Lantern
git diff --stat upstream/        # review
python tools/smoke_test.py --home <test drive folder>
git commit -am "Sync upstream Lantern <short sha>"
```

What the sync does:

- It copies a fixed list of files and folders (see `COPY_FILES`, `COPY_DIRS` and `EXCLUDE` in the script). It leaves out Pi-only pages (`index.html`, `help.html`, `map.html`, PMTiles and books) and systemd/nginx files.
- It applies small **exact-match edits** that turn the Pi's hard-coded paths and ports (for example `/srv/prepper/library.xml` and `127.0.0.1:8099`) into environment variables with the old values as defaults. If an upstream change makes an edit match zero times or more than once, the sync stops with an error, so nothing breaks silently.
- It keeps only OpenStreetMap entries in the Places data (`web/supplies/supplies.json`) and adds the ODbL attribution.
- It rewrites links to the Pi-only map page so they go to Routes.
- It rewrites Pi-only `/california/*.pdf`, `/technical/`, and `/books/` links to local guides, the library, or the rewritten California page, and drops the hotspot address and tailnet microphone note.
- It records the upstream commit in `upstream/UPSTREAM.json`. The Status page shows it.

At run time the gateway (`portable/gateway.py`) loads the upstream apps, then points their module-level
settings at the local services' ports. The Pi's own behavior is unaffected because the defaults are its old values.

Chat and Research live in `portable/chat.py` and `portable/research.py` (not under `upstream/`), and the gateway mounts them onto the Ask app. A sync does not delete them. The Linux code-execution sandbox is not ported.

`upstream/ask/retrieve.py` in this repo includes Lantern's topic shelves and optional embedding re-rank. `portable_patches()` in the sync script strips Prepper Disk wording, points the embedding call at `LANTERN_EMBED_URL` (empty means keyword search, with no request), and keeps the shelf filter when a newer Lantern tree still has the older lines. Those patches do nothing when the source text isn't there, so an older checkout still syncs.

Making these paths configurable in Lantern itself would remove the edit list. It's a small, behavior-neutral refactor that can be done upstream later. It wasn't needed for this edition, and the main Lantern repo and the Pi were not changed.
