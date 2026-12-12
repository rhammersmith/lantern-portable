"""Start, watch and stop the local helper programs. Everything listens on 127.0.0.1 only, on ports picked at start."""
import logging, os, socket, subprocess, threading, time, urllib.request

from . import library, models, paths, winsys

log = logging.getLogger("lantern.services")


def free_port(preferred=0):
    for p in ([preferred] if preferred else []) + [0]:
        s = socket.socket()
        if os.name != "nt":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)   # a port in TIME_WAIT is fine to reuse
        try:
            s.bind(("127.0.0.1", p)); return s.getsockname()[1]
        except OSError:
            continue
        finally:
            s.close()
    raise RuntimeError("no free port")


def http_ok(url, timeout=3):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return 200 <= r.status < 300
    except Exception:
        return False


class Service:
    """One child process. state: not_installed | off | starting | running | failed | stopped"""
    name = "service"
    title = "Service"
    start_timeout = 60

    def __init__(self, mgr):
        self.mgr, self.proc, self.port = mgr, None, free_port()
        self.state, self.detail, self.started_at = "off", "", 0.0
        self._lock = threading.RLock()

    # subclasses
    def installed(self): return True
    def command(self): raise NotImplementedError
    def health_url(self): raise NotImplementedError
    def not_installed_text(self): return "Not installed."
    def cwd(self): return paths.BASE
    def on_failed(self): return False  # return True if it retried with other options

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}"

    def status(self):
        return {"name": self.name, "title": self.title, "state": self.state, "detail": self.detail,
                "port": self.port if self.state in ("starting", "running") else None}

    def start(self):
        with self._lock:
            if self.proc and self.proc.poll() is None:
                return
            if not self.installed():
                self.state, self.detail = "not_installed", self.not_installed_text(); return
            cmd = self.command()
            logf = open(os.path.join(paths.LOGS, f"{self.name}.log"), "ab")
            logf.write(f"\n==== {time.strftime('%Y-%m-%d %H:%M:%S')} start: {' '.join(cmd)}\n".encode())
            logf.flush()
            env = dict(os.environ, TMP=paths.TMP, TEMP=paths.TMP, TMPDIR=paths.TMP)
            try:
                self.proc = subprocess.Popen(cmd, cwd=self.cwd(), stdout=logf, stderr=subprocess.STDOUT,
                                             stdin=subprocess.DEVNULL, env=env, creationflags=winsys.NO_WINDOW)
            except OSError as e:
                self.state, self.detail = "failed", f"Could not start: {e}"; logf.close(); return
            finally:
                pass
            self.mgr.job.add(self.proc)
            self.state, self.detail, self.started_at = "starting", "Starting…", time.time()
            threading.Thread(target=self._watch, args=(self.proc, logf), daemon=True).start()

    def _watch(self, proc, logf):
        try:
            deadline = time.time() + self.start_timeout
            while proc.poll() is None and self.state == "starting":
                if http_ok(self.health_url()):
                    self.state, self.detail = "running", ""
                    log.info("%s running on port %d (%.0fs)", self.name, self.port, time.time() - self.started_at)
                    self.mgr.notify()
                    break
                if time.time() > deadline:
                    self.detail = "Still starting (taking longer than usual)…"
                time.sleep(0.5)
            rc = proc.wait()
            if self.state in ("stopped", "off"):
                return
            log.warning("%s exited with code %s", self.name, rc)
            self.state, self.detail = "failed", f"Stopped unexpectedly (exit code {rc}). See logs/{self.name}.log."
            if self.on_failed():
                self.mgr.notify()
                return
            self.mgr.notify()
        finally:
            logf.close()

    def stop(self):
        with self._lock:
            p, self.proc = self.proc, None
            if self.state != "not_installed":
                self.state, self.detail = "stopped", ""
            if p and p.poll() is None:
                p.terminate()
                try:
                    p.wait(10)
                except subprocess.TimeoutExpired:
                    p.kill()
                    try: p.wait(5)
                    except subprocess.TimeoutExpired: pass
            self.mgr.notify()

    def restart(self):
        self.stop(); self.state = "off"; self.start()


class Kiwix(Service):
    name, title, start_timeout = "library", "Library (kiwix-serve)", 30

    def installed(self):
        return os.path.exists(paths.runtime_exe("kiwix", "kiwix-serve")) and bool(library.zim_files())

    def not_installed_text(self):
        if not os.path.exists(paths.runtime_exe("kiwix", "kiwix-serve")):
            return "kiwix-serve is missing from runtime/kiwix."
        return "No books yet. Open Downloads to add some."

    def command(self):
        return [paths.runtime_exe("kiwix", "kiwix-serve"), "--address=127.0.0.1", f"--port={self.port}",
                "--urlRootLocation=/library", "--threads=4", "--monitorLibrary", "--library", paths.LIBRARY_XML]

    def health_url(self):
        return f"{self.url}/library/"


class Llama(Service):
    name, title, start_timeout = "ai", "AI (llama.cpp)", 300

    def __init__(self, mgr):
        super().__init__(mgr)
        self.backend, self.use_draft, self.tried = None, True, set()

    def choice(self):
        return models.select_ai(paths.settings(), paths.MODELS, winsys.total_ram_bytes())

    def files(self):
        c = self.choice()
        return c["model"], c["mmproj"], c["draft"]

    def model_installed(self):
        return os.path.exists(self.files()[0])

    def exe(self, backend):
        return paths.runtime_exe("llama", backend, "llama-server")

    def pick_backend(self):
        want = paths.settings().get("ai_backend", "auto")
        order = ["vulkan", "cpu"] if want == "vulkan" or (want == "auto" and winsys.has_vulkan()) else ["cpu"]
        for b in order:
            if b not in self.tried and os.path.exists(self.exe(b)):
                return b
        return None

    def installed(self):
        if self.backend is None:
            self.backend = self.pick_backend()
        return self.model_installed() and self.backend is not None

    def not_installed_text(self):
        note = self.choice().get("note") or ""
        if note:
            return note
        if not self.model_installed():
            return "The AI model isn't installed. Open Downloads → Add-ons (about 5 GB)."
        return "llama-server is missing from runtime/llama."

    def command(self):
        s = paths.settings()
        model, mmproj, draft = self.files()
        cmd = [self.exe(self.backend), "-m", model, "-c", str(s.get("ctx", 4096)), "-np", "1",
               "--host", "127.0.0.1", "--port", str(self.port), "--reasoning", "off"]
        if mmproj and os.path.exists(mmproj):
            cmd += ["--mmproj", mmproj]
        if self.use_draft and draft and os.path.exists(draft):
            cmd += ["-md", draft, "--spec-type", "draft-mtp"]
        if int(s.get("threads") or 0) > 0:
            cmd += ["-t", str(int(s["threads"]))]
        if self.backend == "vulkan":
            cmd += ["-ngl", "99"]
        return cmd

    def health_url(self):
        return f"{self.url}/health"

    def on_failed(self):
        """Fall back step by step: drop the speculative-decoding draft model, then the GPU build."""
        if time.time() - self.started_at > 600:
            return False
        if self.use_draft and os.path.exists(self.files()[2] or "\0"):
            log.info("AI: retrying without the MTP draft model"); self.use_draft = False
        elif self.backend == "vulkan":
            log.info("AI: Vulkan build failed, falling back to the CPU build")
            self.tried.add("vulkan"); self.backend = self.pick_backend(); self.use_draft = True
            if not self.backend:
                return False
        else:
            return False
        self.state = "off"; self.proc = None; self.start()
        return True

    def status(self):
        d = super().status()
        d["backend"] = self.backend
        try:
            c = self.choice()
        except Exception:
            c = {}
        d["tier"] = c.get("tier") or ""
        d["label"] = c.get("label") or ""
        d["model_name"] = c.get("model_name") or ""
        if c.get("note") and not d.get("detail"):
            d["detail"] = c["note"]
        return d


class Embed(Service):
    """Optional Qwen3-Embedding server for Ask re-ranking. Absent model: no process and no wait."""
    name, title, start_timeout = "embed", "Ask re-ranking", 120

    def __init__(self, mgr):
        super().__init__(mgr)
        self.model_path, self.exe_path, self._ngl = "", "", []

    def installed(self):
        info = models.select_ai(paths.settings(), paths.MODELS, 0)
        self.model_path = info.get("embed") or ""
        cpu = paths.runtime_exe("llama", "cpu", "llama-server")
        vulkan = paths.runtime_exe("llama", "vulkan", "llama-server")
        if os.path.exists(cpu):
            self.exe_path, self._ngl = cpu, []
        else:
            self.exe_path, self._ngl = vulkan, ["-ngl", "0"]
        return bool(self.model_path and os.path.isfile(self.model_path) and os.path.exists(self.exe_path))

    def not_installed_text(self):
        if not self.model_path:
            return "Optional. Copy a Qwen3-Embedding-0.6B GGUF into data/models to re-rank Ask. Keyword search is used until then."
        return "llama-server is missing from runtime/llama."

    def command(self):
        # --alias embed matches the name Ask sends. --pooling last is what Qwen3-Embedding expects.
        # The CPU build is preferred so this small model doesn't compete with the main model for the GPU.
        return [self.exe_path, "-m", self.model_path, "--embeddings", "--host", "127.0.0.1", "--port", str(self.port),
                "-c", "2048", "-np", "1", "--alias", "embed", "--pooling", "last", *self._ngl]

    def health_url(self):
        return f"{self.url}/health"

    def status(self):
        d = super().status()
        d["label"] = os.path.basename(self.model_path) if self.model_path else ""
        return d


class Routes(Service):
    name, title, start_timeout = "routes", "Routes (GraphHopper)", 240

    def graph_dir(self):
        return paths.data_path(paths.settings()["graph"])

    def installed(self):
        return (os.path.exists(os.path.join(self.graph_dir(), "properties"))
                and os.path.exists(paths.runtime_exe("jre", "bin", "java"))
                and os.path.exists(self.jar()))

    def not_installed_text(self):
        if not os.path.exists(os.path.join(self.graph_dir(), "properties")):
            return "No routing graph yet. Open Downloads → Add-ons for the California routes pack."
        return "Java or GraphHopper is missing from runtime/."

    def jar(self):
        return os.path.join(paths.RUNTIME, "graphhopper", "graphhopper-web.jar")

    def config(self):
        g = self.graph_dir().replace("\\", "/")
        logdir = paths.LOGS.replace("\\", "/")
        tmpl = open(os.path.join(paths.CODE, "runtime-config", "graphhopper.yml"), encoding="utf-8").read()
        cfg = (tmpl.replace("@GRAPH@", g).replace("@PORT@", str(self.port)).replace("@ADMINPORT@", str(free_port()))
                   .replace("@LOGS@", logdir).replace("@PBF@", ""))
        out = os.path.join(paths.MAPS, "graphhopper-serve.yml")
        with open(out, "w", encoding="utf-8") as f:
            f.write(cfg)
        return out

    def command(self):
        s = paths.settings()
        return [paths.runtime_exe("jre", "bin", "java"), f"-Xmx{s.get('routes_heap', '1g')}", "-XX:+UseSerialGC",
                f"-Djava.io.tmpdir={paths.TMP}", "-jar", self.jar(), "server", self.config()]

    def health_url(self):
        return f"{self.url}/health"


class Manager:
    def __init__(self):
        self.job = winsys.KillOnCloseJob()
        self.kiwix, self.ai, self.embed, self.routes = Kiwix(self), Llama(self), Embed(self), Routes(self)
        self.all = [self.kiwix, self.ai, self.embed, self.routes]
        self.on_change = []   # callbacks after ports/services change

    def by_name(self, name):
        return next((s for s in self.all if s.name == name), None)

    def start_all(self):
        library.rebuild()
        self.kiwix.start()
        self.routes.start()
        if paths.settings().get("ai_autostart", True):
            self.ai.start()
        else:
            self.ai.state, self.ai.detail = "off", "Not started (ai_autostart is off in settings)."
        self.embed.start()

    def library_changed(self):
        """Called after a ZIM was added or removed."""
        n = library.rebuild()
        if n and self.kiwix.state not in ("starting", "running"):
            self.kiwix.state = "off"; self.kiwix.start()
        elif not n:
            self.kiwix.stop(); self.kiwix.state, self.kiwix.detail = "not_installed", self.kiwix.not_installed_text()
        self.notify()

    def notify(self):
        for cb in self.on_change:
            try: cb()
            except Exception: log.exception("on_change")

    def stop_all(self):
        for s in reversed(self.all):
            try: s.stop()
            except Exception: log.exception("stop %s", s.name)
