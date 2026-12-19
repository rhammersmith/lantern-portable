Lantern Portable for Windows 10/11 (64-bit) and Apple Silicon Macs: an offline library, AI assistant, Preparedness Coach and router that run from a thumb drive. Nothing is installed on the computer.

**macOS Apple Silicon beta:** download `Lantern-Portable-<version>-macos-arm64.zip`, unzip it, then run `xattr -cr Lantern.app` once to clear Gatekeeper quarantine on this ad-hoc signed Stage 1 build. Double-click **Lantern.app**. The Metal llama.cpp build uses the GPU by default. `Lantern.exe` and `Lantern.app` can share one drive folder and one `data/` directory.

**New in v0.5.0: Apple Silicon Mac support**
- **Apple Silicon (`macos-arm64`) portable build (beta):** `Lantern-Portable-0.5.0-macos-arm64.zip` includes `Lantern.app` with Metal GPU acceleration for local AI (llama.cpp), `kiwix-serve` for the Library, GraphHopper for Routes, and the Temurin 21 JRE that GraphHopper needs. A macOS helper, `tools/build-routes.command`, builds routing data from OpenStreetMap extracts. The same 12 core reference ZIMs are bundled in `data/zims/`.
- **One USB drive for Windows and Mac:** `Lantern.exe` and `Lantern.app` can sit side by side in the same folder and share one `data/` folder (settings, ZIMs, AI models, routes, Prep inventory). Windows keeps its existing `runtime/` layout, so unzipping over v0.4.1 or v0.4.2 upgrades in place and keeps your data.
- **First run on a Mac:** this beta is ad-hoc signed, so macOS may block it after download. Run `xattr -cr Lantern.app` once in Terminal to clear the Gatekeeper quarantine, then double-click **Lantern.app**.

**New in v0.4.2: dead links fixed, UI fixes, link-check test**
- **Dead links fixed:** all 35 guide, Spanish guide, and California links that pointed at `/california/*.pdf` files (not included in the portable edition) now open local guides, the rewritten `/california/` index, or the Library. Old PDF URLs redirect to `/california/`. Dead `/technical/` and `/books/` links, including the one Handbooks used to load its list, now redirect to working pages. The typo "Example County County" is fixed. The sync script reapplies these rewrites, so a future sync from Lantern will not bring the dead links back.
- **UI fixes:** Ask quick-reference citations no longer link back to the Ask page itself; they open the matching guide. Chat now formats Markdown (`**bold**`, lists, headings, `---`, inline code), with any HTML in a reply escaped before formatting. Ask and Translate no longer keep showing **Busy** after the answer has arrived. Prep gaps use singular units for one item (`1 set`, `1 container`, `1 copy`), and the Prep header date is labeled `Updated …`. The Home Guides card has an emoji icon. Spanish guide footers are now in Spanish. Routes no longer shows an error when no map is loaded.
- **Cleanup:** removed leftover Pi hotspot address instructions from the Contact pages and a private-network microphone address from Translate.
- **Tests:** an automated link crawl (`tests/test_link_crawl.py`) now opens every served page and checks that every internal link and asset loads, so dead links are caught before a release.
- **Upgrading from v0.4.1:** you can unzip v0.4.2 over your existing install. Quit Lantern first (right-click the tray icon, **Quit**), extract the zip into the folder that contains the `Lantern\` folder (so it merges into your existing `Lantern\` rather than creating `Lantern\Lantern\`), and choose **Replace**. Your settings, AI models, routes, Prep inventory, and any ZIMs you added are kept.

**New in v0.4.1: core library bundled, lightweight model, first-run setup**
- **Core library in the zip:** the Windows release includes 12 native reference ZIMs (about 138 MB) in `data\zims`, next to `Lantern.exe`. Library works as soon as you unzip. Downloads shows each pack as **Installed**, and can re-download or verify it against the [library-2026-12 release](https://github.com/rhammersmith/lantern-portable/releases/tag/library-2026-12). First-run setup does not ask for those books again. It still offers the AI model when that file is missing. Wikipedia, maps, and other Kiwix books stay optional. The packs are US federal public domain and Distribution Statement A, and each file includes `NOTICE.html`.
- **Lightweight model:** on a PC that reports under 6.5 GB of RAM, Lantern uses Gemma 3 1B IT Q4_K_M (about 806 MB) when that file is installed, and does not start Gemma 4 E4B or 26B-A4B. From 6.5 GB up to 32 GB, Gemma 4 E4B stays the default. 32 GB can still use Gemma 4 26B-A4B when it is installed. Download Gemma 3 1B from **Downloads → Add-ons**.
- **First-run setup:** with no `.gguf` in `data\models` and no `.zim` in `data\zims`, the home page explains which model fits this PC and offers that model plus a short set of offline books, with download progress. **Skip / I'm offline** dismisses the guide. After a model or a book is installed, the normal home page returns.

**New in v0.3.0: Chat, topic shelves, optional re-ranking, RAM-aware models**
- **Chat** (`/chat.html`) is a multi-turn conversation with the offline model. Attach a photo, PDF, or text file. Photos use the Gemma vision projector when that file is installed. Uploads live in `data\tmp\chat` and are deleted after 7 days.
- **Ask** uses the newer topic shelves and quick-reference cards, so a question about latrines, farming, or a deep cut searches the matching books directly.
- **Optional re-ranking:** copy `Qwen3-Embedding-0.6B*.gguf` into `data\models`. If it isn't there, Ask stays on keyword search and does not wait or error.
- **Model tier:** Gemma 4 E4B remains the default. **Downloads → Add-ons** can fetch Gemma 4 26B-A4B (`gemma-4-26B-A4B-it-UD-Q4_K_XL.gguf` plus its vision projector, about 18.2 GB) and optional Qwen3-Embedding-0.6B. Lantern starts 26B only when the PC reports at least about 32 GB of RAM. A smaller PC never launches that file, even if 26B was selected on another computer; it uses E4B, or leaves the AI off if E4B is not installed. The download is refused when the drive would fall below the free-space reserve.
- The Pi's Linux "Run code" sandbox is not included.

**New in v0.2.1: optional Grok online mode** (the v0.2.0 tag build stopped on a flaky download-pause test, so v0.2.1 is the first release with these changes)
- Open **Settings** on the home page and paste a Grok API key from [console.x.ai](https://console.x.ai/). Whenever the PC is online, Ask and Translate let Grok (default model `grok-4.7`) write the answer from the same library excerpts, with the same `[1]` citations. Photos and voice memos always stay offline.
- Before each answer, Lantern tries a 3-second connection to the xAI API. With no internet, no first output within 45 s, or any error, it falls back to the offline Gemma model automatically. With a key, Ask works even if the AI add-on isn't installed.
- Each answer is labeled **Answered by Grok (online)** or **Answered by Gemma (offline)**. **Auto / Offline only** can be set in Settings and on the Ask page.
- **Privacy:** online mode sends your question and the matching library excerpts to xAI. The key is stored in plain text in `data\settings.json` on your drive. It is never in the zip. Use **Remove key** before lending the drive.
- Off by default: with no key, Lantern behaves exactly like v0.1.0.
- The smoke test now also checks the no-key path and a mocked Grok endpoint: answer, request contents, Offline-only, fallback on error, and Translate.

**First run**
1. Format a USB drive (64 GB or larger recommended) as **exFAT**. FAT32 cannot hold files over 4 GB, and most ZIMs and the AI model are larger than that.
2. Unzip `Lantern-Portable-<version>-win64.zip` onto the drive and open the `Lantern` folder.
3. Double-click `Lantern.exe`. The app is **unsigned**, so Windows SmartScreen may say "Windows protected your PC": click **More info**, then **Run anyway**. Windows may also ask about network access. Lantern only listens on 127.0.0.1 (this PC), so you can choose not to allow access from other networks.
4. Your browser opens Lantern. Use **Downloads** to pick ZIMs (Wikipedia, medical, repair guides and more) and the optional add-ons. Lantern keeps 3 GB free on the drive.
5. To quit, right-click the lantern icon in the system tray and choose **Quit**.

**What's included:** the core library (12 reference ZIMs, about 138 MB, in `data\zims`). No AI model and no map data. Download those in the app:
- AI model for Ask/Translate. Gemma 3 1B (about 806 MB, Gemma Terms of Use) on a PC under 6.5 GB of RAM. Gemma 4 E4B (about 5.3 GB, Apache-2.0; 8 GB RAM minimum, 16 GB recommended) on a larger PC.
- California routes pack (682 MB download) and address pack (53 MB), from the [packs-california release](https://github.com/rhammersmith/lantern-portable/releases/tag/packs-california). Data © OpenStreetMap contributors, ODbL 1.0.

**Bundled runtimes** (versions and checksums pinned in `runtimes.json`): kiwix-tools 3.8.1, llama.cpp b13039 (CPU + Vulkan), Eclipse Temurin JRE 21.0.13.1, GraphHopper 11.1. Licenses are on the About page and in THIRD_PARTY_NOTICES.md. Verify the zip with `SHA256SUMS.txt`.

**Known limits:** tested by the automated Windows build (unpacked zip, library, Ask with a tiny test model, routes, downloads) but not yet on many real PCs. USB 2 drives make the AI slow to load. See the README for details.
