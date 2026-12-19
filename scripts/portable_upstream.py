"""Portable-only rewrites applied after Lantern files are copied into upstream/.

Lantern's Pi pages link to PDFs, hotspot addresses and helper apps that this
Windows edition does not ship. The sync script calls apply_tree() so a refresh
from Lantern cannot put those dead links back. The same functions are safe to
run on an already-patched tree.
"""
from __future__ import annotations

import re
from pathlib import Path

COUNTY_TYPO = re.compile(r"Example County County")

PDF_HREF = re.compile(r'href="/california/[^"]+\.pdf"')

WATER_PDFS = (
    "/california/cdc-make-water-safe-during-emergency.pdf",
    "/california/epa-emergency-disinfection-of-drinking-water-2017.pdf",
)

GUIDES_INDEX_LIST = """<h2>Already on this box</h2>
<ul>
  <li><a href="/guides/water.html">Water: store, boil, and bleach</a> and the <a href="/library/">water and sanitation library</a></li>
  <li><a href="/guides/contact.html">Earthquake and tsunami: drop, cover, hold on, then walk uphill and inland</a></li>
  <li><a href="/guides/power.html">Power cuts, generators, and carbon monoxide</a></li>
  <li><a href="/prep/">Preparedness Coach household lists</a></li>
  <li><a href="/library/">The Kiwix library</a>, including disaster playbooks, emergency medicine, MedlinePlus, Ready.gov, and iFixit</li>
</ul>"""

GUIDES_ES_INDEX_LIST = """<h2>Ya están en esta caja</h2>
<ul>
  <li><a href="/guides/es/water.html">Agua: guardar, hervir y tratar con cloro</a></li>
  <li><a href="/guides/es/contact.html">Terremoto y tsunami: agáchese, cúbrase, y camine cuesta arriba</a></li>
  <li><a href="/guides/es/power.html">Apagones, generadores y monóxido de carbono</a></li>
  <li><a href="/library/">La biblioteca Kiwix</a></li>
</ul>"""

CALIFORNIA_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>California guides · Lantern</title>
<link rel="stylesheet" href="/style.css">
<link rel="icon" href="/favicon.ico" sizes="32x32 16x16">
<link rel="icon" type="image/png" href="/favicon-32.png" sizes="32x32">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
</head>
<body>
<header class="top"><a class="home" href="/"><img class="logo" src="/lantern-icon.png" alt="" width="28" height="28">Lantern</a><span class="where">Offline · Coastal California</span></header>
<main class="wrap">
<h1>California guides</h1>
<p class="lead">Earthquake, tsunami, wildfire, water, and household preparedness for California. The short cards and the library on this drive open with no internet.</p>
<div class="banner"><b>Emergency?</b> If a phone works, call <b>911</b>.</div>
<h2>Start here</h2>
<ul>
  <li><a href="/guides/contact.html">Staying in touch, and what to do when the ground shakes</a></li>
  <li><a href="/guides/water.html">Make water safe: boil or bleach</a></li>
  <li><a href="/guides/power.html">Power cuts, generators, and carbon monoxide</a></li>
  <li><a href="/guides/">All short guide cards</a> · <a href="/guides/es/">Guías en español</a></li>
</ul>
<h2>Library on this drive</h2>
<ul>
  <li><a href="/library/">Disaster playbooks, wilderness survival, water and sanitation, emergency medicine, and homesteading</a></li>
  <li><a href="/prep/">Preparedness Coach: what this household still needs</a></li>
  <li><a href="/routes.html">Driving, walking, and bike directions in California</a></li>
</ul>
<p class="small muted">On the coast, a strong earthquake is also a tsunami warning. Walk uphill and inland. Do not wait to see the water.</p>
</main>
<footer><a href="/">← Home</a> · Sources: CDC, EPA, Ready.gov, and the Lantern library packs on this drive.</footer>
</body>
</html>
"""

BOOKS_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Handbooks · Lantern</title>
<link rel="stylesheet" href="/style.css">
<link rel="icon" href="/favicon.ico" sizes="32x32 16x16">
<link rel="icon" type="image/png" href="/favicon-32.png" sizes="32x32">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
</head>
<body>
<header class="top"><a class="home" href="/"><img class="logo" src="/lantern-icon.png" alt="" width="28" height="28">Lantern</a><span class="where">Offline · Coastal California</span></header>
<main class="wrap">
<p class="guide-nav"><a href="/guides/">All guides</a><a href="/guides/water.html">Water</a><a href="/guides/toilets.html">Toilets</a><a href="/guides/cold.html">Cold</a><a href="/guides/heat.html">Heat</a><a href="/guides/wounds.html">Wounds</a><a href="/guides/power.html">Power</a><a href="/guides/contact.html">Contact</a><a href="/guides/radio.html">Radio</a></p>
<h1>Handbooks</h1>
<p class="lead">Where There Is No Doctor and Where There Is No Dentist are Hesperian Health Guides. This drive does not bundle those chapter PDFs. Use the emergency-medicine pack and the rest of the library instead.</p>
<ul>
  <li><a href="/library/">Open the library</a> for emergency medicine, MedlinePlus, CDC, and Ready.gov</li>
  <li><a href="/guides/wounds.html">The short wound card</a></li>
  <li><a href="/quick-reference/lantern-ref-anaphylaxis.html">Severe allergic reaction: quick reference</a></li>
</ul>
<p class="small muted">Hesperian Health Guides publishes those books for free copying when they are given away, not sold. Credit: Hesperian Health Guides, hesperian.org.</p>
</main>
<footer>Lantern · Coastal California. These cards are reminders. They do not replace 911 or a clinician.</footer>
</body>
</html>
"""

ASK_LINK_MAP = {
    '"/ask.html"': '"/guides/water.html"',
    "'/california/tsunami-how-to-survive-cgs.pdf'": "'/california/'",
    "'/california/poison-oak-uc-ipm.pdf'": "'/california/'",
    "'/books/lantern-ref-anaphylaxis.pdf'": "'/quick-reference/lantern-ref-anaphylaxis.html'",
    "'/books/lantern-ref-dry-food-storage.pdf'": "'/quick-reference/lantern-ref-dry-food-storage.html'",
}

ARMY_PDF = (
    '"/library/content/armypubs_en_all_2024-12/armypubs.army.mil/epubs/DR_pubs/DR_a/'
    'ARN14135-TC_4-02.1-002-WEB-3.pdf#page="'
)


def _replace_pdf_hrefs(text: str) -> str:
    def repl(match: re.Match) -> str:
        href = match.group(0)[6:-1]
        if href in WATER_PDFS:
            return 'href="/guides/water.html"'
        return 'href="/california/"'

    return PDF_HREF.sub(repl, text)


def patch_html(rel: str, text: str) -> str:
    rel = rel.replace("\\", "/")
    if rel == "web/california/index.html":
        return CALIFORNIA_PAGE
    if rel == "web/guides/books.html":
        return BOOKS_PAGE

    text = COUNTY_TYPO.sub("Example County", text)
    text = text.replace('href="/map.html"', 'href="/routes.html"')
    text = text.replace('href="/technical/"', 'href="/library/"')
    text = text.replace('href="/technical"', 'href="/library/"')
    text = _replace_pdf_hrefs(text)

    if rel == "web/guides/index.html":
        text = text.replace(
            '<a class="tile" href="/california/"><b>Local papers</b><span>Earthquake, tsunami, wildfire, water, county plans, garden, and poultry.</span></a>',
            '<a class="tile" href="/california/"><b>California guides</b><span>Earthquake, tsunami, wildfire, water, and the library on this drive.</span></a>',
        )
        text = re.sub(
            r"<h2>Already on this box</h2>\s*<ul>.*?</ul>",
            GUIDES_INDEX_LIST,
            text,
            count=1,
            flags=re.S,
        )
        text = text.replace(
            "(Hodgdon 2025, Sierra, Hornady, and the older manuals)",
            "",
        )

    if rel.startswith("web/guides/es/") and rel.endswith(".html"):
        text = text.replace(
            "Lantern · Coastal California. These cards are reminders. They do not replace 911 or a clinician.",
            "Lantern · California costera. Estas tarjetas son recordatorios. No sustituyen al 911 ni a un médico.",
        )

    if rel == "web/guides/es/index.html":
        text = re.sub(
            r"<h2>Ya están en esta caja</h2>\s*<ul>.*?</ul>",
            GUIDES_ES_INDEX_LIST,
            text,
            count=1,
            flags=re.S,
        )
        text = text.replace(
            "<span>Este Wi-Fi, una lista en papel y un punto de reunión.</span>",
            "<span>Una lista en papel y un punto de reunión.</span>",
        )

    if rel == "web/guides/index.html":
        text = text.replace(
            "<span>This Wi-Fi, a paper list, and a meeting place.</span>",
            "<span>A paper list, and a meeting place.</span>",
        )

    if rel == "web/guides/contact.html":
        text = text.replace(
            "<h2>This box</h2>\n<p>The Wi-Fi name is <b>Lantern</b>. Once you join it, open a browser and go to <b>10.42.0.1</b>. The phone will not have internet while it is on this Wi-Fi. That is the point.</p>",
            "<h2>This computer</h2>\n<p>Lantern Portable runs on this computer only. Open the address shown in the browser (it starts with <b>127.0.0.1</b>). Other phones cannot join a Lantern Wi-Fi from this drive.</p>",
        )
        text = text.replace(
            'Read <a href="/california/">how to survive a tsunami</a>.',
            'Read <a href="/california/">the California guides</a>.',
        )

    if rel == "web/guides/es/contact.html":
        text = text.replace(
            "<h2>Esta caja</h2>\n<p>La red Wi-Fi se llama <b>Lantern</b>. Al conectarse, abra el navegador y vaya a <b>10.42.0.1</b>. El teléfono no tendrá internet mientras esté en este Wi-Fi. Así es.</p>",
            "<h2>Esta computadora</h2>\n<p>Lantern Portable funciona solo en esta computadora. Abra la dirección que muestra el navegador (empieza con <b>127.0.0.1</b>). Otros teléfonos no pueden unirse a un Wi-Fi de Lantern desde esta unidad.</p>",
        )
        text = text.replace(
            'Lea <a href="/california/">cómo sobrevivir un tsunami</a>.',
            'Vea <a href="/california/">las guías de California</a>.',
        )

    if rel == "web/guides/water.html":
        text = text.replace(
            'Official cards on this box: <a href="/guides/water.html">CDC Make Water Safe During an Emergency</a> and <a href="/guides/water.html">EPA Emergency Disinfection of Drinking Water</a>. Use only those published figures; do not invent a different dose.',
            'The doses on this card follow CDC and EPA published figures. Use only those figures; do not invent a different dose. More water references are in the <a href="/library/">library</a>.',
        )

    if rel == "web/guides/power.html":
        text = text.replace(
            'The earthquake paper is <a href="/california/">here</a>.',
            'After the shaking, use <a href="/guides/contact.html">the staying-in-touch card</a>.',
        )

    if rel == "web/translate.html":
        text = text.replace(
            'Live microphone recording needs a secure (https) page. Use the secure page for the mic: <a href="https://lantern.&lt;tailnet&gt;.ts.net/translate">https://lantern.&lt;tailnet&gt;.ts.net/translate</a>. On the Lantern Wi-Fi that address works without internet. You can also upload a voice memo here instead.',
            "Live microphone recording needs a secure page. This copy of Lantern is served on 127.0.0.1, which browsers treat as secure. If the mic is blocked, upload a voice memo instead.",
        )
        text = _patch_queue_client(text)
        if "queueUi.markBusy" not in text and "const queueUi = startQueuePoll" in text:
            text = text.replace("$('go').disabled = true;", "queueUi.markBusy(); $('go').disabled = true;")
            text = text.replace(
                "  $('go').disabled = false;\n};",
                "  $('go').disabled = false;\n  queueUi.markIdle();\n};",
            )

    if rel == "web/ask.html":
        text = _patch_queue_client(text)
        text = text.replace(
            """$('srclist').innerHTML = ev.sources.map(s => `<li id="src-${s.n}"><a href="${s.link}" target="_blank">${srcLabel(s)}</a><div class="book">${esc(s.book)}</div></li>`).join('') || '<li class="muted">No matching pages found.</li>';
          $('morelist').innerHTML = ev.more.map(s => `<li><a href="${s.link}" target="_blank">${srcLabel(s)}</a> <span class="muted">· ${esc(s.book)}</span></li>`).join('');""",
            """$('srclist').innerHTML = ev.sources.map(s => `<li id="src-${s.n}">${srcLink(s)}<div class="book">${esc(s.book)}</div></li>`).join('') || '<li class="muted">No matching pages found.</li>';
          $('morelist').innerHTML = ev.more.map(s => `<li>${srcLink(s)} <span class="muted">· ${esc(s.book)}</span></li>`).join('');""",
        )
        if "function srcLink(" not in text:
            text = text.replace(
                "function srcLabel(s) { return `${esc(s.title)}${s.page ? ' (p. ' + s.page + ')' : ''}`; }",
                "function srcLabel(s) { return `${esc(s.title)}${s.page ? ' (p. ' + s.page + ')' : ''}`; }\n"
                "function srcLink(s) {\n"
                "  const label = srcLabel(s);\n"
                "  const href = String(s.link || '');\n"
                "  if (!href || href === '/ask.html' || href === '/ask') return `<span>${label}</span>`;\n"
                "  return `<a href=\"${esc(href)}\" target=\"_blank\">${label}</a>`;\n"
                "}",
            )

    if rel == "web/prep/index.html":
        text = _patch_prep(text)

    if rel == "web/routes.html":
        old = """fetch('/api/mapstyle?theme=' + (dark ? 'dark' : 'light')).then(r => r.json()).then(style => {
  const abs = u => location.origin + u;
  style.sources.openmaptiles.tiles = style.sources.openmaptiles.tiles.map(abs);
  style.sources.ne2_shaded.tiles = style.sources.ne2_shaded.tiles.map(abs);
  style.sprite = abs(style.sprite); style.glyphs = abs(style.glyphs);
  map.setStyle(style);
});"""
        new = """fetch('/api/mapstyle?theme=' + (dark ? 'dark' : 'light')).then(r => r.json()).then(style => {
  const abs = u => location.origin + u;
  if (style.sources && style.sources.openmaptiles && style.sources.openmaptiles.tiles) {
    style.sources.openmaptiles.tiles = style.sources.openmaptiles.tiles.map(abs);
  }
  if (style.sources && style.sources.ne2_shaded && style.sources.ne2_shaded.tiles) {
    style.sources.ne2_shaded.tiles = style.sources.ne2_shaded.tiles.map(abs);
  }
  if (style.sprite) style.sprite = abs(style.sprite);
  if (style.glyphs) style.glyphs = abs(style.glyphs);
  map.setStyle(style);
}).catch(() => {});"""
        text = text.replace(old, new)

    return text


def _patch_queue_client(text: str) -> str:
    if "queueHoldReady" in text:
        return text
    old = """function startQueuePoll(id) {
  const el = document.getElementById(id);
  async function poll() {
    try {
      const s = await (await fetch("/api/queue")).json();
      if (el) el.textContent = fmtQueue(s);
    } catch (e) {
      if (el && el.textContent === "") el.textContent = "Ready";
    }
  }
  poll();
  setInterval(poll, 3000);
}"""
    new = """let queuePollSeq = 0;
let queueHoldReady = false;
function startQueuePoll(id) {
  const el = document.getElementById(id);
  async function poll() {
    const seq = ++queuePollSeq;
    try {
      const s = await (await fetch("/api/queue")).json();
      if (seq !== queuePollSeq) return;
      if (!el) return;
      if (queueHoldReady) { el.textContent = "Ready"; return; }
      el.textContent = fmtQueue(s);
    } catch (e) {
      if (el && el.textContent === "") el.textContent = "Ready";
    }
  }
  poll();
  setInterval(poll, 3000);
  return {
    markBusy() { queueHoldReady = false; },
    markIdle() { queueHoldReady = true; if (el) el.textContent = "Ready"; poll().finally(() => { queueHoldReady = false; }); }
  };
}"""
    if old not in text:
        return text
    text = text.replace(old, new)
    text = text.replace('startQueuePoll("qstatus");', 'const queueUi = startQueuePoll("qstatus");')
    if 'id="f"' in text and "$('f').onsubmit" in text:
        text = text.replace(
            "$('go').disabled = true; $('out').classList.remove('hidden');",
            "queueUi.markBusy(); $('go').disabled = true; $('out').classList.remove('hidden');",
        )
        text = text.replace(
            "  stopTick();\n  $('go').disabled = false;\n};",
            "  stopTick();\n  $('go').disabled = false;\n  queueUi.markIdle();\n};",
        )
    return text


def _patch_prep(text: str) -> str:
    if "function unitFor(" in text:
        return text
    helper = """const fmt = n => (Math.round(n * 100) / 100).toLocaleString();
const UNIT_PAIR = {
  gallon: ['gallon', 'gallons'], gallons: ['gallon', 'gallons'],
  container: ['container', 'containers'], containers: ['container', 'containers'],
  copy: ['copy', 'copies'], copies: ['copy', 'copies'],
  set: ['set', 'sets'], sets: ['set', 'sets'],
  pair: ['pair', 'pairs'], pairs: ['pair', 'pairs'],
  roll: ['roll', 'rolls'], rolls: ['roll', 'rolls'],
  bag: ['bag', 'bags'], bags: ['bag', 'bags'],
  mask: ['mask', 'masks'], masks: ['mask', 'masks'],
  bottle: ['bottle', 'bottles'], bottles: ['bottle', 'bottles'],
  pack: ['pack', 'packs'], packs: ['pack', 'packs'],
  kit: ['kit', 'kits'], kits: ['kit', 'kits'],
  box: ['box', 'boxes'], boxes: ['box', 'boxes'],
  plan: ['plan', 'plans'], plans: ['plan', 'plans'],
  'person-day': ['person-day', 'person-days'], 'person-days': ['person-day', 'person-days'],
  'pet-day': ['pet-day', 'pet-days'], 'pet-days': ['pet-day', 'pet-days'],
  'day of supply': ['day of supply', 'days of supply'], 'days of supply': ['day of supply', 'days of supply']
};
function unitFor(n, unit) {
  const raw = String(unit || '');
  if (!raw || raw === 'done' || raw === 'each') return raw;
  const pair = UNIT_PAIR[raw];
  const one = Math.abs(Number(n) - 1) < 1e-9;
  if (pair) return one ? pair[0] : pair[1];
  if (one && /s$/.test(raw) && !/ss$/.test(raw) && raw !== 'days of supply') return raw.replace(/s$/, '');
  if (!one && !/s$/.test(raw) && raw !== 'each') return raw + 's';
  return raw;
}
function fmtQty(n, unit) {
  const u = unitFor(n, unit);
  return u ? `${fmt(n)} ${u}` : fmt(n);
}
"""
    text = text.replace("const fmt = n => (Math.round(n * 100) / 100).toLocaleString();\n", helper)
    text = text.replace(
        "`Need about ${fmt(n)} ${esc(it.unit)} (${fmt(it.rule.amount)} ${RULE[it.rule.kind]}${it.rule.kind.endsWith('per_day') ? ' × ' + nm[it.id].days + ' days' : ''})`",
        "`Need about ${fmtQty(n, it.unit)} (${fmtQty(it.rule.amount, it.unit)} ${RULE[it.rule.kind]}${it.rule.kind.endsWith('per_day') ? ' × ' + nm[it.id].days + ' days' : ''})`",
    )
    text = text.replace(
        "How many ${esc(it.unit)}",
        "How many ${esc(unitFor(2, it.unit) || it.unit)}",
    )
    text = text.replace(
        "${g.people} ${g.people === 1 ? 'person' : 'people'}${h.pets ? ' · ' + h.pets + ' pet' + (h.pets > 1 ? 's' : '') : ''} · ${new Date().toLocaleDateString()}",
        "${g.people} ${g.people === 1 ? 'person' : 'people'}${h.pets ? ' · ' + h.pets + ' pet' + (h.pets === 1 ? '' : 's') : ''} · Updated ${new Date().toLocaleDateString()}",
    )
    text = text.replace(
        "`${fmt(x.short)} ${esc(x.unit)}<div class=\"small muted\">have ${fmt(x.have)} of ${fmt(x.needed)}</div>`",
        "`${fmtQty(x.short, x.unit)}<div class=\"small muted\">have ${fmt(x.have)} of ${fmt(x.needed)}</div>`",
    )
    text = text.replace(
        "fmt(r.qty) + ' ' + esc(r.unit)",
        "fmtQty(r.qty, r.unit)",
    )
    text = text.replace(
        "${fmt(i.rule.amount)} ${esc(i.unit)} ${RULE[i.rule.kind]}",
        "${fmtQty(i.rule.amount, i.unit)} ${RULE[i.rule.kind]}",
    )
    return text


def patch_ask_app(text: str) -> str:
    text = text.replace(
        '{"title":"CDC/EPA emergency water disinfection (bleach)","book":"Quick reference","link":"/ask.html","page":None,"excerpt":BLEACH_CARD}',
        '{"title":"CDC/EPA emergency water disinfection (bleach)","book":"Quick reference","link":"/guides/water.html","page":None,"excerpt":BLEACH_CARD}',
    )
    for old, new in ASK_LINK_MAP.items():
        text = text.replace(old, new)
    if ARMY_PDF in text:
        text = text.replace(
            'return {"title":title,"book":"Quick reference","link":"/library/content/armypubs_en_all_2024-12/armypubs.army.mil/epubs/DR_pubs/DR_a/ARN14135-TC_4-02.1-002-WEB-3.pdf#page="+str(page),"page":None,"excerpt":card}',
            'return {"title":title,"book":"Quick reference","link":"/guides/wounds.html","page":None,"excerpt":card}',
        )
    text = text.replace(
        'busy = _lock.locked()\n    kind = _job_kind if busy else None',
        'busy = _job_kind is not None\n    kind = _job_kind if busy else None',
    )
    return text


def patch_translate_submit(text: str) -> str:
    """Translate uses button clicks rather than a form submit."""
    if "queueUi.markIdle" in text:
        return text
    # Best-effort: wrap the main translate action if the markers exist.
    if "const queueUi = startQueuePoll" not in text:
        text = _patch_queue_client(text)
    return text


def apply_tree(dst: Path) -> None:
    web = dst / "web"
    if web.exists():
        for path in web.rglob("*.html"):
            rel = path.relative_to(dst).as_posix()
            original = path.read_text(encoding="utf-8")
            patched = patch_html(rel, original)
            if patched != original:
                path.write_text(patched, encoding="utf-8")
    ask = dst / "ask" / "app.py"
    if ask.exists():
        original = ask.read_text(encoding="utf-8")
        patched = patch_ask_app(original)
        if patched != original:
            ask.write_text(patched, encoding="utf-8")
