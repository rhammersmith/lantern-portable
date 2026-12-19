"""Chat renders assistant Markdown as escaped HTML."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHAT = ROOT / "portable" / "web" / "chat.html"


def _extract_renderer():
    html = CHAT.read_text(encoding="utf-8")
    esc = html[html.index("const esc = "): html.index("const fmtSize")]
    render = html[html.index("function inline("): html.index("function download(")]
    return esc + "\nlet blockId = 0; const blocks = {};\n" + render + "\nfunction guessName(){return 'snippet.txt';}\n"


def _render(md):
    script = _extract_renderer() + "\nprocess.stdout.write(JSON.stringify(render(process.argv[1], false)));\n"
    proc = subprocess.run(
        ["node", "-e", script, md],
        capture_output=True,
        text=True,
    )
    if proc.returncode:
        raise AssertionError(proc.stderr or proc.stdout)
    return json.loads(proc.stdout)


def test_chat_markdown_formats_bold_lists_and_rules():
    html = _render(
        "Here are three essentials:\n"
        "• **Bandage (various sizes)**: cover wounds\n"
        "---\n"
        "Use `checklist.txt`."
    )
    assert "<b>Bandage (various sizes)</b>" in html
    assert "**Bandage" not in html
    assert "<hr>" in html
    assert "<code>checklist.txt</code>" in html
    assert "<ul>" in html


def test_chat_markdown_escapes_html_and_script():
    html = _render('Hello <script>alert(1)</script> and <img src=x onerror=alert(1)> **safe**')
    assert "<script>" not in html
    assert "<img" not in html
    assert "&lt;script&gt;" in html
    assert "<b>safe</b>" in html


def test_chat_page_escapes_before_formatting():
    text = CHAT.read_text(encoding="utf-8")
    assert "function renderText(" in text
    assert "inline(esc(" in text
    assert "<hr>" in text
    assert 'src="/vendor/mermaid.min.js"' in text
    assert 'src="/chat-diagrams.js"' in text
