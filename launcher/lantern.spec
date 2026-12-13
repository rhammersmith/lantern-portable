# PyInstaller spec for Lantern.exe (one-folder build: Lantern.exe + app\). Run from the repo root:
#   pyinstaller launcher/lantern.spec --distpath dist --workpath build/pyi --noconfirm
import ast, os, sys
from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
LOCAL = {"retrieve", "addrsearch", "gaps", "supplies_data", "app"}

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

hidden = upstream_imports() + collect_submodules("uvicorn") + ["python_multipart", "multipart", "pystray._win32",
          "portable.gateway", "portable.services", "portable.downloader", "portable.library",
          "portable.chat", "portable.research", "portable.models", "portable.setup",
          "portable.core_library", "lxml.html", "lxml.etree"]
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

icon = os.path.join(ROOT, "build", "lantern.ico")
os.makedirs(os.path.dirname(icon), exist_ok=True)
from PIL import Image
Image.open(os.path.join(ROOT, "upstream", "web", "lantern-icon.png")).save(icon, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

a = Analysis([os.path.join(ROOT, "launcher", "lantern.py")], pathex=[ROOT], binaries=binaries, datas=datas,
             hiddenimports=hidden, excludes=["tkinter", "unittest", "pydoc_data", "test"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Lantern", console=False, icon=icon,
          contents_directory="app", version=None, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="Lantern", upx=False)
