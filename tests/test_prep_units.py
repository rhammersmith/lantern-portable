"""Prep UI singularizes units and labels the gaps date."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREP = ROOT / "upstream" / "web" / "prep" / "index.html"


def _eval(expr):
    html = PREP.read_text(encoding="utf-8")
    start = html.index("const fmt = ")
    end = html.index("const RULE = ")
    script = html[start:end] + f"\nprocess.stdout.write(JSON.stringify({expr}));\n"
    proc = subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True)
    return json.loads(proc.stdout)


def test_singular_quantities_use_singular_units():
    assert _eval("fmtQty(1, 'sets')") == "1 set"
    assert _eval("fmtQty(1, 'containers')") == "1 container"
    assert _eval("fmtQty(1, 'copies')") == "1 copy"
    assert _eval("fmtQty(1, 'set')") == "1 set"
    assert _eval("fmtQty(2, 'set')") == "2 sets"
    assert _eval("fmtQty(28, 'gallons')") == "28 gallons"
    assert _eval("fmtQty(1, 'gallons')") == "1 gallon"
    assert _eval("fmtQty(1, 'each')") == "1 each"


def test_gaps_header_labels_the_date():
    html = PREP.read_text(encoding="utf-8")
    assert "Updated ${new Date().toLocaleDateString()}" in html
