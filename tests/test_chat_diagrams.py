"""Offline Chat diagrams: SVG sanitizer, Mermaid asset, and no CDN links."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

from portable import chat

ROOT = Path(__file__).resolve().parents[1]
CHAT = ROOT / "portable" / "web" / "chat.html"
DIAGRAMS = ROOT / "portable" / "web" / "chat-diagrams.js"
MERMAID = ROOT / "portable" / "web" / "vendor" / "mermaid.min.js"
MERMAID_LICENSE = ROOT / "portable" / "web" / "vendor" / "mermaid.LICENSE.txt"
SPEC = ROOT / "launcher" / "lantern.spec"
CDN = re.compile(r"cdn\.jsdelivr\.net|unpkg\.com|cdnjs\.cloudflare\.com|cdn\.jsdelivr|ajax\.googleapis\.com", re.I)
MERMAID_SHA256 = "bf855332d909c8a5ec994c173e012110dea009ff1fc5d562cd736a76d4971bc5"

XSS_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40" onload="alert(1)">
  <script>alert(1)</script>
  <iframe src="https://evil.example"></iframe>
  <foreignObject><body xmlns="http://www.w3.org/1999/xhtml"><img src=x onerror=alert(1)></body></foreignObject>
  <a href="javascript:alert(1)"><rect width="10" height="10" onclick="alert(1)"/></a>
  <image href="https://evil.example/x.png" width="10" height="10"/>
  <use xlink:href="https://evil.example/x.svg#x"/>
  <rect width="20" height="20" fill="#2f6b4f" style="background:url(https://evil.example/x)"/>
  <circle cx="30" cy="30" r="8" fill="#1d2320"/>
  <text x="4" y="36" fill="#ffffff">OK</text>
</svg>"""

SAFE_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 40">
  <rect x="4" y="4" width="112" height="32" rx="6" fill="#ece8de" stroke="#2f6b4f"/>
  <text x="60" y="25" text-anchor="middle" fill="#1d2320" font-size="14">Water filter</text>
</svg>"""


def _node(script, *args):
    proc = subprocess.run(["node", "-e", script, *args], capture_output=True, text=True)
    if proc.returncode:
        raise AssertionError(proc.stderr or proc.stdout)
    return proc.stdout


def _sanitize(svg):
    script = (
        "const fs = require('fs');\n"
        "globalThis.window = globalThis;\n"
        "eval(fs.readFileSync(process.argv[1], 'utf8'));\n"
        "const out = globalThis.LanternDiagrams.sanitizeSvg(process.argv[2]);\n"
        "process.stdout.write(JSON.stringify(out));\n"
    )
    return json.loads(_node(script, str(DIAGRAMS), svg))


def _extract_renderer():
    html = CHAT.read_text(encoding="utf-8")
    esc = html[html.index("const esc = "): html.index("const fmtSize")]
    render = html[html.index("function inline("): html.index("function download(")]
    return esc + "\nlet blockId = 0; const blocks = {};\n" + render + "\nfunction guessName(){return 'snippet.txt';}\n"


def _render(md, streaming=False):
    script = _extract_renderer() + "\nprocess.stdout.write(JSON.stringify(render(process.argv[1], process.argv[2] === '1')));\n"
    return json.loads(_node(script, md, "1" if streaming else "0"))


def test_sanitize_svg_strips_xss_and_keeps_safe_shapes():
    dirty = _sanitize(XSS_SVG)
    assert dirty is not None
    low = dirty.lower()
    assert "<script" not in low
    assert "<iframe" not in low
    assert "foreignobject" not in low
    assert "onload" not in low
    assert "onclick" not in low
    assert "javascript:" not in low
    assert "https://evil.example" not in low
    assert "<rect" in low and "<circle" in low and "<text" in low
    assert "OK" in dirty

    clean = _sanitize(SAFE_SVG)
    assert clean is not None
    assert 'viewBox="0 0 120 40"' in clean or 'viewbox="0 0 120 40"' in clean
    assert "Water filter" in clean
    assert "<rect" in clean and "<text" in clean
    assert "script" not in clean.lower()


def test_sanitize_svg_rejects_non_svg_and_data_urls():
    assert _sanitize("<div>nope</div>") is None
    sneaky = _sanitize('<svg viewBox="0 0 10 10"><a href="data:text/html,hi"><rect width="10" height="10"/></a></svg>')
    assert sneaky is not None
    assert "data:" not in sneaky.lower()
    assert "<rect" in sneaky


def test_chat_markdown_marks_closed_diagrams_and_waits_while_streaming():
    closed = _render("Plan:\n```mermaid\nflowchart LR\n  A-->B\n```\nDone.")
    assert 'class="diagram"' in closed
    assert 'data-kind="mermaid"' in closed
    assert "Download SVG" in closed
    assert "flowchart LR" in closed

    streaming = _render("Plan:\n```mermaid\nflowchart LR\n  A--", streaming=True)
    assert 'class="diagram"' not in streaming
    assert "writing" in streaming
    assert "flowchart LR" in streaming

    svg = _render("```svg\n" + SAFE_SVG + "\n```")
    assert 'data-kind="svg"' in svg
    assert "&lt;svg" in svg  # source stays escaped until the sanitizer runs

    bad = _render("```svg\n<p>not a diagram</p>\n```")
    assert 'class="diagram"' not in bad
    assert "&lt;p&gt;not a diagram&lt;/p&gt;" in bad


def test_chat_page_loads_local_diagram_scripts_only():
    html = CHAT.read_text(encoding="utf-8")
    assert 'src="/chat-diagrams.js"' in html
    assert 'src="/vendor/mermaid.min.js"' in html
    assert "hydrateDiagrams" in html
    assert CDN.search(html) is None
    diagrams = DIAGRAMS.read_text(encoding="utf-8")
    assert CDN.search(diagrams) is None
    assert "http://" not in diagrams.replace("http://www.w3.org/2000/svg", "").replace("http://www.w3.org/1999/xlink", "")
    assert "https://" not in diagrams


def test_vendored_mermaid_is_the_pinned_offline_build():
    data = MERMAID.read_bytes()
    assert len(data) > 1_000_000
    # Git may rewrite LF to CRLF on Windows; pin the official LF bytes.
    assert hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest() == MERMAID_SHA256
    text = data.decode("utf-8", "replace")
    assert "13.0.0" in text
    assert "cdn.jsdelivr.net" not in text
    assert "unpkg.com" not in text
    license_text = MERMAID_LICENSE.read_text(encoding="utf-8")
    assert "MIT License" in license_text
    spec = SPEC.read_text(encoding="utf-8")
    assert 'os.path.join(ROOT, "portable", "web")' in spec


def test_chat_system_prompt_mentions_mermaid_and_svg():
    prompt = chat.CHAT_SYSTEM
    assert "mermaid" in prompt.lower()
    assert "svg" in prompt.lower()
    assert "viewBox" in prompt
    assert prompt.count("\n") >= 6
