# PyInstaller spec for Lantern.exe (one-folder: Lantern.exe + app\) or Lantern.app on macOS.
# Run from the repo root:
#   pyinstaller launcher/lantern.spec --distpath dist --workpath build/pyi --noconfirm
import ast, os, sys
from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
LOCAL = {"retrieve", "addrsearch", "gaps", "supplies_data", "app"}
IS_MAC = sys.platform == "darwin"

def upstream_imports():
    """Lantern's upstream code is loaded at run time, so tell PyInstaller what it imports."""
    mods = set()
    for sub in ("ask", "prep"):
        d = os.path.join(ROOT, "upstream", sub)
        for f in os.listdir(d):
            if f.endswith(".py"):
                for node in ast.walk(ast.parse(open(os.path.join(d, f), encoding="utf-8").read())):
                    if isinstance(node, ast.Import):
                        mods.update(a.name for a in node.names)
                    elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                        mods.add(node.module)
    return sorted(m for m in mods if m.split(".")[0] not in LOCAL)

tray_backend = "pystray._darwin" if IS_MAC else "pystray._win32"
hidden = upstream_imports() + collect_submodules("uvicorn") + ["python_multipart", "multipart", tray_backend,
          "portable.gateway", "portable.services", "portable.downloader", "portable.library",
          "portable.chat", "portable.research", "portable.models", "portable.setup",
          "portable.core_library", "lxml.html", "lxml.etree"]
if IS_MAC:
    hidden += ["pystray._darwin", "objc", "AppKit", "Foundation", "Quartz"]
datas, binaries = [], []
for pkg in ("pillow_heif",):
    d, b, h = collect_all(pkg); datas += d; binaries += b; hidden += h
datas += [
    (os.path.join(ROOT, "upstream"), "upstream"),
    (os.path.join(ROOT, "portable", "web"), os.path.join("portable", "web")),
    (os.path.join(ROOT, "runtime-config"), "runtime-config"),
    (os.path.join(ROOT, "addons.json"), "."),
    (os.path.join(ROOT, "lantern_core_library.json"), "."),
    (os.path.join(ROOT, "tools", "build-routes.ps1"), "tools"),
    (os.path.join(ROOT, "LICENSE"), "licenses"),
    (os.path.join(ROOT, "THIRD_PARTY_NOTICES.md"), "licenses"),
]
if IS_MAC:
    datas.append((os.path.join(ROOT, "tools", "build-routes.command"), "tools"))

icon = os.path.join(ROOT, "build", "lantern.ico")
os.makedirs(os.path.dirname(icon), exist_ok=True)
from PIL import Image
src_icon = Image.open(os.path.join(ROOT, "upstream", "web", "lantern-icon.png")).convert("RGBA")
src_icon.save(icon, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

icns = None
if IS_MAC:
    icns = os.path.join(ROOT, "build", "lantern.icns")
    iconset = os.path.join(ROOT, "build", "lantern.iconset")
    os.makedirs(iconset, exist_ok=True)
    at = chr(64)
    for size, name in (
        (16, "icon_16x16.png"), (32, "icon_16x16" + at + "2x.png"),
        (32, "icon_32x32.png"), (64, "icon_32x32" + at + "2x.png"),
        (128, "icon_128x128.png"), (256, "icon_128x128" + at + "2x.png"),
        (256, "icon_256x256.png"), (512, "icon_256x256" + at + "2x.png"),
        (512, "icon_512x512.png"), (1024, "icon_512x512" + at + "2x.png"),
    ):
        src_icon.resize((size, size), Image.Resampling.LANCZOS).save(os.path.join(iconset, name))
    import subprocess
    subprocess.check_call(["iconutil", "-c", "icns", iconset, "-o", icns])

a = Analysis([os.path.join(ROOT, "launcher", "lantern.py")], pathex=[ROOT], binaries=binaries, datas=datas,
             hiddenimports=hidden, excludes=["tkinter", "unittest", "pydoc_data", "test"], noarchive=False)
pyz = PYZ(a.pure)
exe_kw = dict(exclude_binaries=True, name="Lantern", console=False, icon=(icns or icon), version=None, upx=False)
if not IS_MAC:
    exe_kw["contents_directory"] = "app"
exe = EXE(pyz, a.scripts, [], **exe_kw)
coll = COLLECT(exe, a.binaries, a.datas, name="Lantern", upx=False)
if IS_MAC:
    version = "0.0.0"
    for line in open(os.path.join(ROOT, "portable", "__init__.py"), encoding="utf-8"):
        if line.startswith("__version__"):
            version = line.split("=", 1)[1].strip().strip('"').strip("'")
            break
    app = BUNDLE(coll, name="Lantern.app", icon=icns, bundle_identifier="app.lantern.portable",
                 info_plist={
                     "CFBundleName": "Lantern",
                     "CFBundleDisplayName": "Lantern",
                     "CFBundleShortVersionString": version,
                     "LSUIElement": True,
                     "NSHighResolutionCapable": True,
                 })
