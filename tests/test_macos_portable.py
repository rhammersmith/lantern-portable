"""macOS .app path resolution, dual-platform runtime lookup, and Metal llama backend selection."""
import json
import os
from pathlib import Path

from portable import paths
from portable.services import Llama

ROOT = Path(__file__).resolve().parents[1]


def test_frozen_macos_app_resolves_to_folder_containing_the_bundle(monkeypatch):
    exe = "/Volumes/USB/Lantern/Lantern.app/Contents/MacOS/Lantern"
    monkeypatch.setattr(paths.sys, "frozen", True, raising=False)
    monkeypatch.setattr(paths.sys, "executable", exe)
    monkeypatch.delenv("LANTERN_HOME", raising=False)
    assert paths._frozen_base(exe) == "/Volumes/USB/Lantern"
    assert paths.base_dir() == "/Volumes/USB/Lantern"


def test_frozen_windows_exe_still_uses_the_exe_folder(monkeypatch):
    exe = r"E:\Lantern\Lantern.exe"
    monkeypatch.delenv("LANTERN_HOME", raising=False)
    # _frozen_base is separator-agnostic enough for a POSIX test host: no .app in the path.
    assert paths._frozen_base("/mnt/usb/Lantern/Lantern.exe") == "/mnt/usb/Lantern"
    monkeypatch.setattr(paths.sys, "frozen", True, raising=False)
    monkeypatch.setattr(paths.sys, "executable", "/mnt/usb/Lantern/Lantern.exe")
    assert paths.base_dir() == "/mnt/usb/Lantern"
    assert exe.endswith("Lantern.exe")


def test_lantern_home_overrides_bundle_path(monkeypatch, tmp_path):
    monkeypatch.setenv("LANTERN_HOME", str(tmp_path))
    monkeypatch.setattr(paths.sys, "frozen", True, raising=False)
    monkeypatch.setattr(paths.sys, "executable", str(tmp_path / "Lantern.app" / "Contents" / "MacOS" / "Lantern"))
    assert paths.base_dir() == str(tmp_path)


def _touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")
    return path


def test_windows_runtime_lookup_keeps_legacy_layout(monkeypatch, tmp_path):
    runtime = tmp_path / "runtime"
    legacy = _touch(runtime / "kiwix" / "kiwix-serve.exe")
    _touch(runtime / "llama" / "cpu" / "llama-server.exe")
    _touch(runtime / "graphhopper" / "graphhopper-web.jar")
    monkeypatch.setattr(paths, "RUNTIME", str(runtime))
    monkeypatch.setattr(paths, "IS_WIN", True)
    monkeypatch.setattr(paths, "EXE", ".exe")
    monkeypatch.setattr(paths, "platform_id", lambda: "win64")
    assert paths.runtime_exe("kiwix", "kiwix-serve") == str(legacy)
    assert paths.runtime_exe("llama", "cpu", "llama-server") == str(runtime / "llama" / "cpu" / "llama-server.exe")
    assert paths.llama_server("cpu").endswith(os.path.join("llama", "cpu", "llama-server.exe"))
    assert paths.runtime_exe("graphhopper", "graphhopper-web.jar") == str(runtime / "graphhopper" / "graphhopper-web.jar")


def test_windows_runtime_lookup_accepts_win64_folder(monkeypatch, tmp_path):
    runtime = tmp_path / "runtime"
    keyed = _touch(runtime / "win64" / "kiwix" / "kiwix-serve.exe")
    monkeypatch.setattr(paths, "RUNTIME", str(runtime))
    monkeypatch.setattr(paths, "EXE", ".exe")
    monkeypatch.setattr(paths, "platform_id", lambda: "win64")
    assert paths.runtime_exe("kiwix", "kiwix-serve") == str(keyed)


def test_macos_runtime_lookup_uses_platform_folder_and_shared_jar(monkeypatch, tmp_path):
    runtime = tmp_path / "runtime"
    serve = _touch(runtime / "macos-arm64" / "kiwix" / "kiwix-serve")
    metal = _touch(runtime / "macos-arm64" / "llama" / "metal" / "llama-server")
    java = _touch(runtime / "macos-arm64" / "jre" / "bin" / "java")
    jar = _touch(runtime / "graphhopper" / "graphhopper-web.jar")
    # Windows leftovers on a dual-boot USB must not be selected on macOS.
    _touch(runtime / "kiwix" / "kiwix-serve.exe")
    _touch(runtime / "llama" / "cpu" / "llama-server.exe")
    monkeypatch.setattr(paths, "RUNTIME", str(runtime))
    monkeypatch.setattr(paths, "EXE", "")
    monkeypatch.setattr(paths, "platform_id", lambda: "macos-arm64")
    assert paths.runtime_exe("kiwix", "kiwix-serve") == str(serve)
    assert paths.llama_server("metal") == str(metal)
    assert paths.llama_server("cpu") == str(metal)
    assert paths.runtime_exe("jre", "bin", "java") == str(java)
    assert paths.runtime_exe("graphhopper", "graphhopper-web.jar") == str(jar)


def test_macos_jre_contents_home_fallback(monkeypatch, tmp_path):
    runtime = tmp_path / "runtime"
    java = _touch(runtime / "macos-arm64" / "jre" / "Contents" / "Home" / "bin" / "java")
    monkeypatch.setattr(paths, "RUNTIME", str(runtime))
    monkeypatch.setattr(paths, "EXE", "")
    monkeypatch.setattr(paths, "platform_id", lambda: "macos-arm64")
    assert paths.runtime_exe("jre", "bin", "java") == str(java)


class _Mgr:
    def notify(self):
        pass

    class job:
        @staticmethod
        def add(proc):
            pass


def test_macos_auto_backend_selects_metal(monkeypatch, tmp_path):
    runtime = tmp_path / "runtime"
    metal = _touch(runtime / "macos-arm64" / "llama" / "metal" / "llama-server")
    monkeypatch.setattr(paths, "RUNTIME", str(runtime))
    monkeypatch.setattr(paths, "EXE", "")
    monkeypatch.setattr(paths, "platform_id", lambda: "macos-arm64")
    monkeypatch.setattr(paths, "settings", lambda: {"ai_backend": "auto"})
    llama = Llama(_Mgr())
    assert llama.pick_backend() == "metal"
    llama.backend = "metal"
    llama.files = lambda: (str(tmp_path / "m.gguf"), "", "")
    cmd = llama.command()
    assert cmd[0] == str(metal)
    assert "-ngl" in cmd and cmd[cmd.index("-ngl") + 1] == "99"


def test_macos_cpu_backend_disables_gpu_offload(monkeypatch, tmp_path):
    runtime = tmp_path / "runtime"
    _touch(runtime / "macos-arm64" / "llama" / "metal" / "llama-server")
    monkeypatch.setattr(paths, "RUNTIME", str(runtime))
    monkeypatch.setattr(paths, "EXE", "")
    monkeypatch.setattr(paths, "platform_id", lambda: "macos-arm64")
    monkeypatch.setattr(paths, "settings", lambda: {"ai_backend": "cpu", "ctx": 4096, "threads": 0})
    llama = Llama(_Mgr())
    assert llama.pick_backend() == "cpu"
    llama.backend = "cpu"
    llama.files = lambda: (str(tmp_path / "m.gguf"), "", "")
    cmd = llama.command()
    assert cmd[cmd.index("-ngl") + 1] == "0"


def test_windows_backend_order_is_unchanged(monkeypatch, tmp_path):
    runtime = tmp_path / "runtime"
    vulkan = _touch(runtime / "llama" / "vulkan" / "llama-server.exe")
    cpu = _touch(runtime / "llama" / "cpu" / "llama-server.exe")
    monkeypatch.setattr(paths, "RUNTIME", str(runtime))
    monkeypatch.setattr(paths, "EXE", ".exe")
    monkeypatch.setattr(paths, "platform_id", lambda: "win64")
    monkeypatch.setattr(paths, "settings", lambda: {"ai_backend": "auto"})
    monkeypatch.setattr("portable.services.winsys.has_vulkan", lambda: True)
    llama = Llama(_Mgr())
    assert llama.pick_backend() == "vulkan"
    llama.backend = "vulkan"
    llama.files = lambda: (str(tmp_path / "m.gguf"), "", "")
    monkeypatch.setattr(paths, "settings", lambda: {"ai_backend": "auto", "ctx": 4096, "threads": 0})
    cmd = llama.command()
    assert cmd[0] == str(vulkan)
    assert cmd[cmd.index("-ngl") + 1] == "99"
    monkeypatch.setattr("portable.services.winsys.has_vulkan", lambda: False)
    llama.tried = set()
    assert llama.pick_backend() == "cpu"
    assert cpu.exists()


def test_runtimes_json_keeps_windows_pins_and_adds_verified_macos_urls():
    spec = json.loads((ROOT / "runtimes.json").read_text(encoding="utf-8"))
    win = {r["id"]: r for r in spec["runtimes"]}
    assert win["kiwix"]["url"].endswith("kiwix-tools_win-x86_64-3.8.1.zip")
    assert win["kiwix"]["sha256"] == "fcd01ed2b93e9a68632c7863c83b9f66bf64406a66357be1df7b8b75596f3e45"
    assert win["llama-cpu"]["version"] == "b13039"
    assert win["llama-vulkan"]["dest"] == "llama/vulkan"
    assert win["jre"]["dest"] == "jre"
    mac = {r["id"]: r for r in spec["platforms"]["macos-arm64"]}
    assert mac["kiwix"]["url"] == "https://download.kiwix.org/release/kiwix-tools/kiwix-tools_macos-arm64-3.8.1.tar.gz"
    assert mac["kiwix"]["sha256"] == "222e8398ca50ac005a7e92cf0116e0c83e3c44c79cab0bb7f6537943d517e8d3"
    assert mac["kiwix"]["dest"] == "macos-arm64/kiwix"
    assert mac["llama-metal"]["version"] == "b13039"
    assert mac["llama-metal"]["url"].endswith("llama-b13039-bin-macos-arm64.tar.gz")
    assert mac["llama-metal"]["sha256"] == "22eb455b4d87560774477f0e52eb1e1bd44888e1775a14d77c4748a198f45741"
    assert mac["llama-metal"]["dest"] == "macos-arm64/llama/metal"
    assert mac["jre"]["url"].endswith("OpenJDK21U-jre_aarch64_mac_hotspot_21.0.13.1_2.tar.gz")
    assert mac["jre"]["sha256"] == "848feb1906c7de79de4f8391636042193fbd46eff86e26299506c4656f62c260"
    assert mac["jre"]["strip"] == 1
    assert mac["graphhopper"]["sha256"] == win["graphhopper"]["sha256"]
    assert mac["graphhopper"]["dest"] == "graphhopper/graphhopper-web.jar"


def test_fetch_runtimes_unpacks_macos_tar_symlinks(tmp_path):
    import importlib.util
    import tarfile
    spec = importlib.util.spec_from_file_location("fetch_runtimes", ROOT / "tools" / "fetch_runtimes.py")
    fetch_runtimes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fetch_runtimes)

    src = tmp_path / "llama"
    src.mkdir()
    (src / "libggml-metal.1.2.0.dylib").write_bytes(b"metal")
    os.symlink("libggml-metal.1.2.0.dylib", src / "libggml-metal.dylib")
    (src / "llama-server").write_bytes(b"server")
    os.chmod(src / "llama-server", 0o755)
    archive = tmp_path / "llama.tar.gz"
    with tarfile.open(archive, "w:gz") as t:
        t.add(src, arcname="llama-b13039")
    dest = tmp_path / "out"
    fetch_runtimes.unpack(str(archive), str(dest), strip=1, keep=["llama-server", "*.dylib", "LICENSE*"])
    assert (dest / "llama-server").is_file()
    assert (dest / "libggml-metal.dylib").is_symlink()
    assert os.readlink(dest / "libggml-metal.dylib") == "libggml-metal.1.2.0.dylib"
