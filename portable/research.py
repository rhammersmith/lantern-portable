"""Library research for Chat, using the same local llama-server as Ask.

The Pi edition runs this loop on a separate model. Portable asks the model already loaded for Chat.
If that model is down, or it never calls the search tools, Chat falls back to one library search.
Nothing here runs code or touches the network.
"""
import json, re, urllib.request

MAX_STEPS = 6
MAX_READS = 4
READ_CHARS = 2200
SOURCE_CHARS = 1300

SYSTEM = """You are the research assistant for Lantern, an offline emergency library (medical books, survival and farming manuals,
repair guides, Wikipedia, Q&A sites, old how-to books). Your job is to FIND the best passages for the question, not to answer it.
Steps: call search_library with short keyword queries (2-5 words). Look at the titles and snippets. If they are off topic,
search again with different words (synonyms, the technical term, the plain term). Call read_source on the 2-4 most promising
results to check they really answer the question. Then call finish with the ids that best answer it (1-4 ids, best first).
Prefer practical how-to and medical-reference sources over news, history or fiction. Do at most 3 searches and read at most 3 sources.
Always end with finish. Be quick: do not explain your reasoning at length."""

TOOLS = [
    {"type": "function", "function": {"name": "search_library", "description": "Search the offline library. Returns ids, titles, books and short snippets.",
     "parameters": {"type": "object", "properties": {"query": {"type": "string", "description": "2-5 keywords"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "read_source", "description": "Read the most relevant part of one search result, by id.",
     "parameters": {"type": "object", "properties": {"id": {"type": "integer"}}, "required": ["id"]}}},
    {"type": "function", "function": {"name": "finish", "description": "Done researching: give the ids of the best sources, best first.",
     "parameters": {"type": "object", "properties": {"ids": {"type": "array", "items": {"type": "integer"}}}, "required": ["ids"]}}},
]


def local_up(llm_base):
    """True when the local llama-server answers /health. A refused connection returns immediately."""
    if not llm_base:
        return False
    url = str(llm_base).rstrip("/") + "/health"
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            return 200 <= getattr(r, "status", 200) < 300
    except Exception:
        return False


def _call(llm_base, messages):
    url = str(llm_base).rstrip("/") + "/v1/chat/completions"
    body = json.dumps({"messages": messages, "tools": TOOLS, "tool_choice": "auto",
                       "max_tokens": 800, "temperature": 0.2}).encode()
    req = urllib.request.Request(url, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)["choices"][0]["message"]


def run(question, context, g, step_cb=None):
    """Blocking research loop (run it in a thread). Returns (sources, steps).

    sources are Chat-format dicts with n, title, book, link, page, excerpt.
    step_cb(text) is called with lines like 'Searching: water filter'.
    """
    llm = str(g.get("LLM") or "")
    retrieve = g["retrieve"]
    kiwix_text, pdf_text, excerpt, nice_book = g["_kiwix_text"], g["_pdf_text"], g["_excerpt"], g["nice_book"]
    found, texts, read_ids, steps = {}, {}, [], []

    def note(s):
        steps.append(s)
        if step_cb:
            step_cb(s)

    def full_text(i):
        if i not in texts:
            r = found[i]
            texts[i] = (pdf_text(r) if r["src"] == "pdf" else kiwix_text(r["link"])) or r.get("snippet", "")
        return texts[i]

    def tool(name, args):
        if name == "search_library":
            q = str(args.get("query") or "")[:120]
            note(f"Searching: {q}")
            _, res = retrieve.search(q, k=8, use_llm=False)
            out = []
            for r in res:
                key = (r["link"], r.get("page"))
                i = next((k for k, v in found.items() if (v["link"], v.get("page")) == key), None)
                if i is None:
                    i = len(found) + 1
                    found[i] = r
                snip = re.sub(r"\s+", " ", r.get("snippet") or "")[:200]
                out.append(f"[{i}] {r['title'][:90]} ({nice_book(r['book'])}): {snip}")
            return "\n".join(out) or "No results. Try other words."
        if name == "read_source":
            i = int(args.get("id") or 0)
            if i not in found:
                return "No such id."
            if len(read_ids) >= MAX_READS and i not in read_ids:
                return "Reading limit reached. Call finish now."
            note(f"Reading: {found[i]['title'][:70]}")
            if i not in read_ids:
                read_ids.append(i)
            kw = retrieve.keywords(question)
            return excerpt(full_text(i), kw, size=READ_CHARS, second=600, cap=READ_CHARS + 400)
        return "Unknown tool."

    msgs = [{"role": "system", "content": SYSTEM}]
    if context:
        msgs.append({"role": "user", "content": "Earlier in this conversation (for context only):\n" + context[-1500:]})
        msgs.append({"role": "assistant", "content": "Understood."})
    msgs.append({"role": "user", "content": "Question: " + question})
    chosen = None
    for _ in range(MAX_STEPS):
        m = _call(llm, msgs)
        calls = m.get("tool_calls") or []
        if not calls:
            break
        msgs.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": calls})
        for c in calls:
            fn = c.get("function", {})
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except Exception:
                args = {}
            if fn.get("name") == "finish":
                chosen = [int(x) for x in (args.get("ids") or []) if str(x).lstrip("-").isdigit() and int(x) in found][:4]
                break
            msgs.append({"role": "tool", "tool_call_id": c.get("id", ""), "content": tool(fn.get("name"), args)})
        if chosen is not None:
            break
    if not chosen:
        chosen = read_ids[:4] or list(found)[:3]
    if not chosen:
        return [], steps
    kw = retrieve.keywords(question)
    sources, seen = [], set()
    for i in chosen:
        r = found[i]
        key = (retrieve.canon_title_dedupe(re.sub(r"^.{0,40}?[–—-]\s+", "", r["title"])), r.get("page"))
        if key in seen:
            continue
        seen.add(key)
        sources.append({"n": len(sources) + 1, "title": r["title"], "book": nice_book(r["book"]), "link": r["link"],
                        "page": r.get("page"), "excerpt": excerpt(full_text(i), kw, size=SOURCE_CHARS, second=400, cap=SOURCE_CHARS + 300)})
    return sources, steps
