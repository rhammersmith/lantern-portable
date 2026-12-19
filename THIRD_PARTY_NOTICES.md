# Third-party notices

Lantern Portable (MIT) bundles the programs below in `runtime\` and `app\` of the release zip. Exact versions and download checksums are in `runtimes.json` and in `runtime\VERSIONS.json` on the drive. Source code for every component is available from the linked repositories at the listed version.

| Component | Version | License | Source |
|---|---|---|---|
| kiwix-tools (kiwix-serve, kiwix-manage, kiwix-search) incl. libkiwix, libzim, ICU | 3.8.1 | GPL-3.0-or-later (ICU: Unicode License) | https://github.com/kiwix/kiwix-tools/tree/3.8.1 , https://github.com/kiwix/libkiwix , https://github.com/openzim/libzim |
| llama.cpp (llama-server, ggml), Windows CPU and Vulkan builds, Mac Metal build | b13039 | MIT (LLVM OpenMP runtime: Apache-2.0 with LLVM exception) | https://github.com/ggml-org/llama.cpp/tree/b13039 |
| GraphHopper (graphhopper-web) | 11.1 | Apache-2.0 | https://github.com/graphhopper/graphhopper/tree/11.1 |
| Eclipse Temurin JRE | 21.0.13.1+2 | GPL-2.0 with Classpath Exception | https://github.com/adoptium/temurin21-binaries/releases/tag/jdk-21.0.13.1%2B2 |
| CPython | 3.12 | PSF-2.0 | https://www.python.org |
| FastAPI / Starlette / Uvicorn / HTTPX / python-multipart | see requirements.txt | MIT / BSD-3-Clause / BSD-3-Clause / BSD-3-Clause / Apache-2.0 | PyPI |
| lxml | 6.2.1 | BSD-3-Clause (libxml2/libxslt: MIT) | https://lxml.de |
| Pillow / pillow-heif (libheif, libde265) | 13.0.0 / 1.9.0 | MIT-CMU (HPND) / BSD-3-Clause (libheif, libde265: LGPL-3.0) | PyPI |
| pystray | 0.19.5 | LGPL-3.0 | https://github.com/moses-palmer/pystray |
| PyInstaller bootloader | 6.22.3 | GPL-2.0 with bootloader exception | https://github.com/pyinstaller/pyinstaller |
| MapLibre GL JS (via Lantern) | see file header | BSD-3-Clause | https://github.com/maplibre/maplibre-gl-js |
| Mermaid (mermaid.min.js, Chat diagrams) | 13.0.0 | MIT | https://github.com/mermaid-js/mermaid/tree/mermaid%4013.0.0 |
| Microsoft Visual C++ runtime DLLs (msvcp140, vcruntime140, vcruntime140_1), app-local | 14.x | Microsoft Visual C++ Redistributable license (distributable code) | https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files |

The full license texts ship inside each component's folder where the upstream archive includes them (`runtime\jre\legal\`, `runtime\llama\*\LICENSE*`), and inside the Python packages' metadata in `app\`. kiwix-tools' Windows archive has no license file. Its license is GPL-3.0: https://www.gnu.org/licenses/gpl-3.0.txt

## Core library (included in the Windows release zip)

Twelve native Lantern reference packs, about 138 MB, in `data\zims` of a release built from a version tag or a manual workflow run. The same files are published individually, and as `lantern-core-library-2026-12.zip`, on https://github.com/rhammersmith/lantern-portable/releases/tag/library-2026-12 . Filenames, sizes, and SHA-256 checksums are pinned in `lantern_core_library.json`. Each ZIM includes `NOTICE.html`. The texts are US federal public domain and Distribution Statement A. They are not stored in the git repository.

## Data and models (downloaded by the user, not bundled)

- **Kiwix ZIM books**: each keeps its own license and attribution, shown in the library. The core library above is separate from these.
- **Gemma 4 E4B (GGUF by Unsloth)**: Apache-2.0. https://huggingface.co/unsloth/gemma-4-E4B-it-qat-GGUF (pinned revision in `addons.json`).
- **Optional models** (downloaded from Add-ons, or copied into `data\models`; not bundled in the zip): Gemma 3 1B, GGUF by Unsloth, https://huggingface.co/unsloth/gemma-3-1b-it-GGUF (pinned revision in `addons.json`), Gemma Terms of Use (https://ai.google.dev/gemma/terms). Lantern uses this model when the PC reports under 6.5 GB of RAM. Gemma 4 26B-A4B, GGUF by Unsloth, https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF (pinned revision in `addons.json`), Apache-2.0. Qwen3-Embedding-0.6B, https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF (pinned revision in `addons.json`), Apache-2.0. Lantern starts the 26B model only on a PC that reports at least about 32 GB of RAM.
- **OpenStreetMap data** (routes pack, place search, address pack, Places page): © OpenStreetMap contributors, Open Database License 1.0. https://www.openstreetmap.org/copyright
- **Lantern content** (upstream/): MIT. The Preparedness Coach lists and quick-reference cards quote or paraphrase US Government public-domain sources (Ready.gov/FEMA, CDC, NOAA, NIH/NIAID, USDA FSIS), each cited on the item.
