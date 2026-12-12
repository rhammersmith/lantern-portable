"""The Lantern sync keeps Portable's embedding switch and drops Prepper Disk wording."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_sync():
    spec = importlib.util.spec_from_file_location("sync_from_lantern", ROOT / "scripts" / "sync_from_lantern.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SNIPPET = """\
SEM_TIMEOUT = 6
SEM_INSTRUCT = "x"
LAST_SEM = {"used": False}

def _embed(texts):
    import json as _j, urllib.request as _u
    body = _j.dumps({"model": "embed", "input": texts}).encode()
    req = _u.Request("http://127.0.0.1:8081/v1/embeddings", body, {"Content-Type": "application/json"})
    return body

def semantic_rerank(question, items):
    LAST_SEM.update(used=False, ms=0, error="")
    head = items
# owners-manual|prepperdisk|lantern
"""


def test_embed_patch_is_local_and_idempotent():
    mod = load_sync()
    once = mod.portable_patches("ask/retrieve.py", SNIPPET)
    assert "prepperdisk" not in once
    assert "127.0.0.1:8081" not in once
    assert "EMBED_URL" in once
    assert "if not EMBED_URL" in once
    twice = mod.portable_patches("ask/retrieve.py", once)
    assert twice == once
    assert mod.portable_patches("ask/app.py", "prepperdisk|") == "prepperdisk|"
