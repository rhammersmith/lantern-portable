# Lantern Portable

Lantern Portable is the thumb-drive edition of [Lantern](https://github.com/rhammersmith/Lantern), an offline
knowledge box for emergencies. Unzip it onto a USB drive, double-click **Lantern.exe** on Windows or **Lantern.app** on an Apple Silicon Mac, and your browser opens a local
site with:

- **Library**: offline books served by `kiwix-serve`. The Windows release zip includes the Lantern core library, 12 native reference packs (about 138 MB) in `data\zims`. Wikipedia, maps, and other books still come from the [Kiwix](https://kiwix.org) catalog.
- **Downloads**: the core library (re-download or SHA-256 check against the [`library-2026-12` release](https://github.com/rhammersmith/lantern-portable/releases/tag/library-2026-12)), plus the Kiwix catalog, with search, language and category filters, sizes, a free-space check, resumable downloads and checksum checks. Add-ons cover Gemma 3 1B (for a PC under 6.5 GB of RAM), the Gemma 4 E4B model, an optional Gemma 4 26B-A4B model (about 18.2 GB, only run on a PC with 32 GB of RAM), an optional embedding model for Ask, the routes pack and the address pack.
- **Ask, Chat and Translate**: Lantern's library-grounded assistant, a multi-turn chat page, and a translator, running on [llama.cpp](https://github.com/ggml-org/llama.cpp) with the same Gemma 4 E4B model and settings as Lantern (`-c 4096`, `--reasoning off`, vision projector). This is an optional add-on. **Chat** (`/chat.html`) keeps a conversation in the browser and can attach a photo, PDF, or text file. Chat can draw offline Mermaid diagrams and sanitized inline SVG sketches. **Optional online mode:** add a Grok API key in **Settings**, and Grok writes Ask and Translate answers from the same library sources whenever the PC is online. It falls back to the offline model automatically (see [Online mode (Grok)](#online-mode-grok)). Chat itself stays on the offline model.
- **Routes**: driving, walking and bike directions anywhere in California with [GraphHopper](https://github.com/graphhopper/graphhopper), plus place search and street-address search. These are optional packs.
- **Preparedness Coach**: a household inventory and prioritized gap lists for outages and disasters, using lists from Ready.gov, CDC and NOAA.
- **Places**: where to find medicine, water, fuel and tools around the Monterey Bay area, using OpenStreetMap data. **Guides** and **California guides** come from Lantern, rewritten so they point at the library and local cards on this drive.

No installer and no admin rights are needed. Lantern only listens on this computer (`127.0.0.1`) and writes only inside its own folder.

<p align="center">
  <img src="assets/screenshots/portable-home.png" alt="Lantern Portable home page" width="49%">
  <img src="assets/screenshots/portable-downloads.png" alt="Built-in ZIM downloader" width="49%">
</p>
<p align="center">
  <img src="assets/screenshots/ask-grok-phone.png" alt="Ask: a cited answer labeled with the engine that wrote it" width="24%">
  <img src="assets/screenshots/coach-gaps-phone.png" alt="Preparedness Coach gap list for a sample household" width="24%">
  <img src="assets/screenshots/portable-settings.png" alt="Settings: optional Grok online mode" width="49%">
</p>
<p align="center"><sub>Real pages. The home page, Downloads, Settings and Coach (with a sample household) are from the portable app. The Ask page shown is the same app running on Lantern, answered by Grok in online mode.</sub></p>

## Built with Grok

- **Built with Grok Build and Grok Bot**, like [Lantern](https://github.com/rhammersmith/Lantern), whose development with Grok
  started on 26 November 2026. The portable edition was built and tested on 6 December 2026: the launcher, downloader, Windows CI and this README.
- **The Grok API powers the optional online mode** for Ask and Translate (and Lantern's admin bot on the Pi).
- **Gemma runs everything offline.** Gemma 4 E4B on llama.cpp answers on most PCs, and Gemma 3 1B answers on a PC with under 6.5 GB of RAM. The offline model is the automatic fallback whenever no key is set or the internet is down.

## Requirements

| | Minimum | Recommended |
|---|---|---|
| Windows | 10 or 11, 64-bit (x64) | |
| Mac | Apple Silicon (M1 or later), macOS 14 or later recommended | Stage 1 beta: ad-hoc signed `Lantern.app` |
| RAM | 4 GB (library, routes, Coach, and Gemma 3 1B) | **8 GB minimum for Gemma 4 E4B; 16 GB recommended.** Under 6.5 GB, Lantern uses Gemma 3 1B. 32 GB lets Lantern use Gemma 4 26B-A4B when that model is on the drive |
| Drive | 1 GB for the app; add space for books and add-ons | 64 GB or more, USB 3 |
| Internet | Only for the AI model, extra books, and add-ons. The release zip already has the core library. | |

On Windows the AI uses the CPU by default. If the PC has a Vulkan-capable GPU driver, Lantern tries the Vulkan build first and falls back to the CPU build if that fails. On Apple Silicon, Lantern starts the Metal build of `llama-server` with GPU offload on (`-ngl 99`) and falls back to CPU layers if Metal fails.

## Format the drive as exFAT

Use **exFAT**, not FAT32. FAT32 can't hold files over 4 GB, and the AI model (4.2 GB) and many books (Wikipedia is about 100 GB) are bigger than that. To format in Windows, right-click the drive in File Explorer, choose **Format…**, set **File system** to exFAT, and click Start. Formatting erases the drive. NTFS also works on Windows. exFAT also works on macOS and Linux if you want to copy files from another computer. The downloader refuses files over 4 GB on a FAT32 drive and explains why.

## First run

1. Download `Lantern-Portable-<version>-win64.zip` or `Lantern-Portable-<version>-macos-arm64.zip` from [Releases](https://github.com/rhammersmith/lantern-portable/releases), or the latest build artifact from [Actions](https://github.com/rhammersmith/lantern-portable/actions).
2. Unzip it to the drive. You get a `Lantern` folder. You can copy both zips into the same folder: `Lantern.exe` and `Lantern.app` share `data/`, and each platform keeps its own helpers under `runtime/`.
3. Windows: open the folder and double-click **Lantern.exe**. The first time, Windows SmartScreen may say *"Windows protected your PC"*, because the app isn't code-signed. Click **More info**, then **Run anyway**.
   Mac (Stage 1 ad-hoc signed beta): Gatekeeper will block a downloaded app. In Terminal, `cd` to the `Lantern` folder and run `xattr -cr Lantern.app`, then double-click **Lantern.app**.
4. Your browser opens `http://127.0.0.1:8470/`, or another free port if 8470 is taken. A Lantern icon also appears in the Windows tray (bottom right) or the Mac menu bar, with Open, Downloads, Status, service status, Open data folder, Open logs folder and **Quit Lantern**.
5. The release zip already has the core library in `data\zims` (12 books, about 138 MB). **Library** works as soon as Lantern opens. The home page does not ask you to download those books again. If the drive has no AI model yet, **first-run setup** reads this PC's RAM and the free space on the drive and offers the model that fits. **Skip / I'm offline** dismisses that guide (saved on the drive). A drive with no books at all (a build from source, or a copy with `data\zims` emptied) offers the same 12 packs from setup. Once a model is installed, the normal home page is what you see. Wikipedia, maps, and other Kiwix books stay optional.
6. Open **Downloads**:
   - **Recommended** starts with the **core library**: each pack shows **Installed** when the file is already in `data\zims`. **Verify SHA-256** checks the files against `lantern_core_library.json`. Missing packs download from the [`library-2026-12` release](https://github.com/rhammersmith/lantern-portable/releases/tag/library-2026-12). Below that is an optional set of Kiwix books.
   - **Browse catalog** searches the whole Kiwix catalog, which has about 3,000 books.
   - **Add-ons** has Gemma 3 1B (about 806 MB, for a PC under 6.5 GB of RAM), Gemma 4 E4B (about 5.3 GB, for larger PCs), an optional Gemma 4 26B-A4B model (about 18.2 GB; Lantern runs it only on a PC that reports at least 32 GB of RAM), an optional Qwen3-Embedding model (about 639 MB), the California routes pack (682 MB download, 1.3 GB installed) and the address pack (53 MB download, 179 MB installed). A download that would drop the drive below the free-space reserve is refused.
7. Quit from the tray icon. Lantern stops all its helper programs. Windows also stops them if Lantern.exe itself is killed, because they run in a job object.

Running Lantern.exe a second time just opens the browser to the copy that's already running. Only one copy runs per folder.

### Downloader details

- The core library is pinned in `lantern_core_library.json` (filename, size, and SHA-256 for each of the 12 packs, plus the combined zip the release build unpacks). Each pack downloads from `https://github.com/rhammersmith/lantern-portable/releases/download/library-2026-12/`. The file is moved into `data\zims` only after the size and SHA-256 match.
- Other books come from the Kiwix OPDS catalog (`library.kiwix.org/catalog/v2`). Each book's Metalink file gives its exact size and **SHA-256**. The download goes through `download.kiwix.org`, which picks a mirror.
- Downloads resume with HTTP range requests after a pause, a dropped connection or a restart. The partial file is re-hashed first, so the final checksum still covers the whole file.
- A file is only moved into place after its size and checksum match. A mismatch deletes the partial file and reports an error.
- Lantern always keeps **3 GB free**: a download that would go below that is refused. You can change this with `free_space_guard_gb` in `data\settings.json`.
- When a download finishes, the book is added to the library right away, and Ask can search it.
- ZIM files you copy into `data\zims` yourself show up after **Downloads → On this drive → Rescan** or the next start.

## Drive layout

```
Lantern\
  Lantern.exe            Windows tray launcher (PyInstaller, windowed)
  Lantern.app            Mac menu-bar launcher (optional; can sit beside Lantern.exe)
  build-routes.cmd       Windows: build a routing graph from any .osm.pbf with the bundled Java
  build-routes.command   Mac: the same helper
  README.txt
  app\                   Windows Python runtime + Lantern's web app (upstream\), portable pages, licenses\
  runtime\
    kiwix\               Windows kiwix-serve, kiwix-manage 3.8.1
    llama\cpu\           Windows llama-server b13039 (CPU)
    llama\vulkan\        Windows llama-server b13039 (Vulkan)
    jre\                 Windows Eclipse Temurin 21 JRE
    macos-arm64\         Mac helpers (kiwix, llama/metal, jre); kept apart from the Windows files
    graphhopper\         graphhopper-web 11.1 jar (shared)
    VERSIONS.json
  data\                  everything you add (created on first run)
    zims\                books (.zim). The release zip already contains the 12 core-library packs.
    models\              AI model files (.gguf)
    maps\                graph-california\, places.db, addresses.db
    prep\prep.db         Preparedness Coach household + inventory (+ backups\)
    index\pdf.db         PDF search index (empty unless you add one)
    library.xml          generated at every start (drive letters change between PCs)
    settings.json        optional overrides (see below)
    downloads\           partial downloads
    tmp\                 temp files for Lantern and its helpers
  logs\                  lantern.log, library.log, ai.log, routes.log, graphhopper.log
```

Everything uses paths relative to the folder that holds `Lantern.exe` or `Lantern.app`. `TEMP` and `TMP` point to `data\tmp`, and Java's temp directory does too. Unzipping a newer Windows build over v0.4.1 or v0.4.2 still finds the helpers in `runtime\kiwix`, `runtime\llama` and `runtime\jre`.

### settings.json

`data\settings.json` is optional. These are the defaults:

```json
{"port": 8470, "open_browser": true, "ai_autostart": true, "ai_backend": "auto",
 "model": "models/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf", "mmproj": "models/gemma-4-E4B-it-qat-mmproj-F16.gguf",
 "draft": "models/mtp-gemma-4-E4B-it.gguf", "model_tier": "auto", "setup_skipped": false, "ctx": 4096, "threads": 0,
 "graph": "maps/graph-california", "places_db": "maps/places.db", "addresses_db": "maps/addresses.db",
 "routes_heap": "1g", "free_space_guard_gb": 3}
```

Online mode adds `grok_api_key`, `online_mode` (`auto` or `offline`) and `grok_model` (default `grok-4.7`). These are set on the **Settings** page (see below).

`ai_backend` can be `auto`, `cpu`, `vulkan` (Windows) or `metal` (Mac). If the MTP draft model (used to speed up answers) fails, Lantern restarts the AI without it.

`model_tier` can be `auto` (the default), `light`, `e4b`, or `26b`.

- **Under 6.5 GiB of RAM** (a 4 GB Windows laptop reports about this or less), auto uses Gemma 3 1B (`gemma-3-1b-it-Q4_K_M.gguf`, about 806 MB) when that file is in `data\models`. Gemma 4 E4B and Gemma 4 26B-A4B are not started, even if Settings says E4B or 26B, because they can run out of memory or slow to a crawl. If only a larger model is on the drive, the AI stays off and the status line says so.
- **From 6.5 GiB up to 30 GiB**, auto uses Gemma 4 E4B.
- **30 GiB and up** (a 32 GB PC often reports a little less than 32), auto uses Gemma 4 26B-A4B when both `gemma-4-26B-A4B-it*.gguf` and a matching `mmproj` file are in `data\models`. Otherwise it uses E4B.

Choosing 26B in Settings, or a model path that names that file, does not start 26B under 30 GiB. Choosing Gemma 3 1B in Settings does start that file on a larger PC, when you want the small model on purpose. A `model` path that names some other file (the CI smoke test uses a tiny GGUF this way) is loaded as-is, including on a 4 GB PC. `setup_skipped` is set when you choose **Skip / I'm offline** on the first-run guide.

### Chat

Open **Chat** on the home page. The conversation is saved in this browser. Attached files are stored in `data\tmp\chat` and deleted after 7 days, or sooner if they add up to more than 2 GB. Photos are sent to the vision projector when that `mmproj` file is installed with the model. **Library** runs one search before the reply. **Research** asks the same local model to search and read a few passages first; if the model isn't running or doesn't call the search tools, Chat uses one library search instead.

The Pi edition can also run Python in a Linux sandbox. That is not part of Lantern Portable, and the Chat page has no Run code control.

### Optional embedding model

Ask ranks library hits with keywords. **Downloads → Add-ons** can fetch `Qwen3-Embedding-0.6B-Q8_0.gguf` (or you can copy any `Qwen3-Embedding-0.6B*.gguf` into `data\models`). Lantern then starts a second, small `llama-server` and re-ranks the top keyword hits by meaning. If that file is not there, Ask does not look for it and does not wait.

### Online mode (Grok)

Lantern Portable works fully offline. If you want, open **Settings** (on the home page) and paste a Grok API key from
[console.x.ai](https://console.x.ai/). Then, whenever the PC is online, Ask and Translate let Grok write the answer:

- Lantern still searches the library on the drive first and sends Grok the same numbered excerpts, so answers keep their sources and citations. Photos and voice memos always use the offline model.
- Before each answer it tries a 3-second connection to the xAI API. With no internet, no first output within 45 s, or any error, the offline model answers instead. If the AI add-on isn't installed, Ask still works online.
- Each answer is labeled **Answered by Grok (online)** or **Answered by Gemma (offline)**. **Answers: Auto / Offline only** can be set in Settings for the whole drive, and on the Ask page for this browser.
- **Privacy:** online mode sends your question and the matching library excerpts to xAI.
- **Where the key is stored:** in plain text in `data\settings.json` on the drive (`grok_api_key`). It is never in the release zip, and the app never shows it again after you save it. Anyone with the drive can read it, so use a key with a spending limit and click **Remove key** before lending the drive.

## Routes and addresses

- **Routes pack (recommended)**: a prebuilt GraphHopper 11.1 graph for California, with car, foot and bike profiles plus contraction hierarchies, the same setup as Lantern. It also includes the place-search index. The [packs workflow](.github/workflows/packs.yml) builds it from the Geofabrik California extract and publishes it to the [`packs-california` release](https://github.com/rhammersmith/lantern-portable/releases/tag/packs-california). Install it from Downloads → Add-ons.
- **Build it yourself**: `build-routes.cmd C:\path\california-latest.osm.pbf` on Windows, or `./build-routes.command california-latest.osm.pbf` on a Mac, builds `data\maps\graph-california` with the bundled Java. Quit Lantern first. California needs about 6 GB of free RAM and 20 to 60 minutes. For another region, run `build-routes.cmd oregon-latest.osm.pbf oregon 8g` (or the `.command` helper), which also points Lantern at the new graph. Place search for other regions needs the Linux build step (see [docs/PACKS.md](docs/PACKS.md)).
- **Address pack**: California street addresses from OpenStreetMap, built with Lantern's `build_address_index.py`. Lantern on the Pi also merges government address files (NAD, county open data). Those are left out of the published pack, but [docs/PACKS.md](docs/PACKS.md) explains how to add the clearly free ones.
- **Map background**: the Routes page draws its map from a Kiwix maps ZIM if one is installed, for example `maps_en_united-states-of-america`, which is about 16.6 GB and is listed under Recommended. Without one, routes still work on a plain background.

## Licenses and attribution

- This project: MIT (see [LICENSE](LICENSE)). It reuses code and pages from [Lantern](https://github.com/rhammersmith/Lantern) (MIT, same author), vendored in `upstream/`.
- Bundled programs: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and the in-app **About & licenses** page. They are kiwix-tools (GPL-3.0), llama.cpp (MIT), GraphHopper (Apache-2.0), Eclipse Temurin (GPL-2.0 with Classpath Exception), Python and its packages, and the Microsoft C++ runtime DLLs.
- Data: OpenStreetMap data is © OpenStreetMap contributors, available under the [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The routes, places and address packs are derived databases offered under the ODbL, and their build scripts are in this repository. The Gemma 4 model is Apache-2.0. Each Kiwix book keeps its own license. Preparedness Coach lists and quick-reference cards come from US Government public-domain sources. AI models are not stored in this repository or the release zip. The release zip does include the Lantern core library, 12 reference ZIMs (about 138 MB) that are US federal public domain and Distribution Statement A, each with `NOTICE.html` inside. Those ZIM files are not stored in the git repository. The combined zip and the individual files are on the [`library-2026-12` release](https://github.com/rhammersmith/lantern-portable/releases/tag/library-2026-12).
- Content rules from Lantern still apply. Ask won't invent medicine doses, reloading data or mushroom IDs, and medical answers tell you to get professional help.

## Known limits

- **SmartScreen, Gatekeeper, and antivirus**: Lantern.exe is unsigned, and the Stage 1 Mac beta is only ad-hoc signed. Clear quarantine with `xattr -cr Lantern.app` before the first Mac run. PyInstaller apps are sometimes flagged by antivirus heuristics as false positives. The build is reproducible from this repo's GitHub Actions workflow, and the release lists SHA-256 checksums.
- **USB 2 drives are slow**: the AI model loads in a minute or more, and first searches in big books are slow. Use USB 3 and a fast drive.
- **AI speed**: a typical Ask takes about 20 to 90 seconds on a modern laptop CPU. Under 6.5 GB of RAM, Lantern uses Gemma 3 1B instead of Gemma 4 E4B. Between 6.5 and 8 GB, Gemma 4 E4B may be slow.
- **One user**: the site is only reachable from the computer it runs on. That's on purpose: there is no hotspot, no login and no remote admin as on the Pi.
- **Not from Lantern**: the hotspot, firewall, Tailscale, the admin bot, the PDF full-text index of the Pi's collection, California map tiles (PMTiles), Lantern's media server, and the Linux code-execution sandbox are not part of this edition. Chat's Research mode uses the local model instead of a second machine.
- **Places** covers the Monterey Bay area only, like Lantern's.

## Development

- `python scripts/sync_from_lantern.py ../Lantern` refreshes `upstream/` from a Lantern checkout. See [docs/SYNC.md](docs/SYNC.md).
- To run from source on Windows, macOS or Linux: `pip install -r requirements.txt`, put runtimes under `runtime/` (`python tools/fetch_runtimes.py --dest .` on Windows or Apple Silicon), then run `python launcher/lantern.py`.
- For a smoke test, run `python tools/smoke_test.py --home <drive folder> [--exe <drive folder>\Lantern.exe] [--expect-ai] [--expect-routes] [--online]`. On a Mac the executable is `Lantern.app/Contents/MacOS/Lantern`.
- Unit tests: `python -m pytest -q tests` (topic shelves, quick-reference cards, embedding fallback, the three RAM model tiers, first-run setup, Chat uploads, macOS path and runtime lookup).
- CI: [build.yml](.github/workflows/build.yml) builds on `windows-latest` and `macos-15` (Apple Silicon). Each job downloads pinned runtimes and checks their sha256, builds Lantern.exe or Lantern.app, zips the drive folder, then unpacks it fresh and runs the smoke test with a tiny test ZIM, a tiny GGUF model and an Andorra routing graph. Version tags (`v*`) and manual runs also download `lantern-core-library-2026-12.zip`, check its SHA-256, and extract the 12 packs into `data\zims` inside the zip. Pull-request builds skip that download. Version tags (`v*`) publish both zips as a release.
