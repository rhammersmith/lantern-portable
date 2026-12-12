"""Point Ask's files at a temp library before any test imports retrieve or app."""
import os, sqlite3, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASK = ROOT / "upstream" / "ask"
HOME = Path(tempfile.mkdtemp(prefix="lantern-test-"))
(HOME / "data" / "index").mkdir(parents=True)
(HOME / "data" / "models").mkdir()
(HOME / "chat").mkdir()

XML = HOME / "library.xml"
XML.write_text("""<?xml version="1.0" encoding="UTF-8"?>
<library version="20110515">
  <book id="med" name="mdwiki_en_all" title="MDWiki" language="eng"/>
  <book id="fic" name="gutenberg_en_lcc-pz_en" title="Fiction shelf" language="eng"/>
  <book id="craft" name="crafts.en" title="Crafts" language="eng"/>
  <book id="es" name="wikipedia_es" title="Wiki ES" language="spa"/>
</library>
""", encoding="utf-8")

PDF = HOME / "data" / "index" / "pdf.db"
db = sqlite3.connect(PDF)
db.executescript("""
CREATE TABLE docs(id INTEGER PRIMARY KEY, zim TEXT, path TEXT, title TEXT, n_pages INT, status TEXT, UNIQUE(zim, path));
CREATE VIRTUAL TABLE pages USING fts5(title, body, doc_id UNINDEXED, page UNINDEXED, tokenize = 'porter unicode61 remove_diacritics 2');
""")
db.commit()
db.close()

os.environ["LANTERN_HOME"] = str(HOME)
os.environ["LANTERN_LIBRARY_XML"] = str(XML)
os.environ["LANTERN_PDF_DB"] = str(PDF)
os.environ["LANTERN_PLACES_DB"] = str(HOME / "places.db")
os.environ["LANTERN_ADDRESSES_DB"] = str(HOME / "addresses.db")
os.environ["LANTERN_SETTINGS_FILE"] = str(HOME / "settings.json")
os.environ["LANTERN_GROK_ENV_FILE"] = ""
os.environ["LANTERN_CHAT_DIR"] = str(HOME / "chat")
os.environ["LANTERN_ASK_CONFIG"] = str(HOME / "ask_config.json")
os.environ.pop("LANTERN_EMBED_URL", None)
os.environ.pop("XAI_API_KEY", None)

sys.path.insert(0, str(ASK))
sys.path.insert(0, str(ROOT))
