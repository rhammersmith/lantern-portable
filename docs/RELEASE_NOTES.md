Lantern Portable for Windows 10/11 (64-bit): an offline library, AI assistant, Preparedness Coach and router that run from a thumb drive. Nothing is installed on the PC.

**First run**
1. Format a USB drive (64 GB or larger recommended) as **exFAT**. FAT32 cannot hold files over 4 GB, and most ZIMs and the AI model are larger than that.
2. Unzip `Lantern-Portable-<version>-win64.zip` onto the drive and open the `Lantern` folder.
3. Double-click `Lantern.exe`. The app is **unsigned**, so Windows SmartScreen may say "Windows protected your PC": click **More info**, then **Run anyway**. Windows may also ask about network access. Lantern only listens on 127.0.0.1 (this PC), so you can choose not to allow access from other networks.
4. Your browser opens Lantern. Use **Downloads** to pick ZIMs (Wikipedia, medical, repair guides and more) and the optional add-ons. Lantern keeps 3 GB free on the drive.
5. To quit, right-click the lantern icon in the system tray and choose **Quit**.

**What's included:** no books, AI model or map data. Download them in the app:
- AI model for Ask/Translate (Gemma 4 E4B, about 5.3 GB, Apache-2.0; 8 GB RAM minimum, 16 GB recommended)
- California routes pack (682 MB download) and address pack (53 MB), from the [packs-california release](https://github.com/rhammersmith/lantern-portable/releases/tag/packs-california). Data © OpenStreetMap contributors, ODbL 1.0.

**Bundled runtimes** (versions and checksums pinned in `runtimes.json`): kiwix-tools 3.8.1, llama.cpp b13039 (CPU + Vulkan), Eclipse Temurin JRE 21.0.13.1, GraphHopper 11.1. Licenses are on the About page and in THIRD_PARTY_NOTICES.md. Verify the zip with `SHA256SUMS.txt`.

**Known limits:** tested by the automated Windows build (unpacked zip, library, Ask with a tiny test model, routes, downloads) but not yet on many real PCs. USB 2 drives make the AI slow to load. See the README for details.
