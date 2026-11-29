"""Novel finder: searches only free, openly downloadable books (archive.org items that are not
lending-restricted, and Project Gutenberg through its public Gutendex API when reachable)."""
import asyncio
import httpx
from urllib.parse import urlencode

IA_SEARCH = "https://archive.org/advancedsearch.php"
IA_META = "https://archive.org/metadata/"
IA_DL = "https://archive.org/download/"
GUT = "https://gutendex.com/books"
PREF = ("epub", "pdf", "txt")  # preferred order when choosing a file
MAX_BYTES = 49 * 1024 * 1024  # Telegram bot upload limit is 50 MB


def _arabic(s):
    return any("\u0600" <= ch <= "\u06ff" for ch in s)


async def _ia_files(cl, ident):
    try:
        r = await cl.get(IA_META + ident)
        d = r.json()
    except Exception:
        return None
    if d.get("is_dark") or (d.get("metadata") or {}).get("access-restricted-item") == "true":
        return None
    best = {}
    for f in d.get("files", []):
        n = f.get("name", "")
        ext = n.rsplit(".", 1)[-1].lower()
        if ext in PREF and f.get("source") in ("original", "derivative") and "_text" not in n and not n.endswith("_djvu.txt"):
            size = int(f.get("size") or 0)
            if 0 < size <= MAX_BYTES and ext not in best:
                best[ext] = {"url": IA_DL + ident + "/" + httpx.URL(n).raw_path.decode().lstrip("/"), "ext": ext, "size": size, "name": n}
    return [best[e] for e in PREF if e in best] or None


async def _ia_query(cl, qq, limit):
    params = {"q": qq + " AND mediatype:texts AND NOT access-restricted-item:true AND NOT collection:(inlibrary OR printdisabled)",
              "fl[]": ["identifier", "title", "creator"], "rows": limit, "output": "json", "sort[]": "downloads desc"}
    try:
        r = await cl.get(IA_SEARCH, params=params)
        return r.json()["response"]["docs"]
    except Exception:
        return []


async def search_ia(cl, q, limit=25):
    q = q.replace('"', " ").replace("(", " ").replace(")", " ").strip()
    qs = [f'(title:({q}) OR creator:({q}))',
          f'(subject:({q}) OR description:({q}) OR ({q}))']
    lists = await asyncio.gather(*[_ia_query(cl, x, limit) for x in qs])
    seen, docs = set(), []
    for lst in lists:
        for d in lst:
            if d["identifier"] not in seen:
                seen.add(d["identifier"])
                docs.append(d)
    docs = docs[:40]
    files = await asyncio.gather(*[_ia_files(cl, d["identifier"]) for d in docs])
    out = []
    for d, f in zip(docs, files):
        if f:
            cr = d.get("creator")
            cr = ", ".join(cr) if isinstance(cr, list) else (cr or "")
            out.append({"title": str(d.get("title", d["identifier"]))[:80], "author": cr[:50], "src": "archive.org",
                        "id": d["identifier"], "files": f})
    return out


async def search_wikisource(cl, q, limit=6):
    """Wikisource (Arabic and English): free-licensed / public-domain texts, exported to EPUB by Wikimedia's ws-export."""
    out = []
    for lang in ("ar", "en"):
        try:
            r = await cl.get(f"https://{lang}.wikisource.org/w/api.php", params={
                "action": "query", "list": "search", "srsearch": q, "format": "json", "srlimit": 20, "srnamespace": 0})
            hits = r.json()["query"]["search"]
        except Exception:
            continue
        n = 0
        for h in hits:
            t = h["title"]
            if "/" in t or h.get("size", 0) < 300:
                continue
            url = "https://ws-export.wmcloud.org/?" + urlencode({"format": "epub", "lang": lang, "page": t})
            out.append({"title": t[:80], "author": "", "src": f"wikisource.{lang}", "id": t,
                        "files": [{"url": url, "ext": "epub", "size": 0, "name": t}]})
            n += 1
            if n >= limit:
                break
    return out


async def search_gut(cl, q, limit=6):
    try:
        r = await cl.get(GUT, params={"search": q})
        res = r.json()["results"][:limit]
    except Exception:
        return []
    out = []
    for b in res:
        fm = b.get("formats", {})
        files = []
        for ext, keys in (("epub", ("application/epub+zip",)), ("txt", ("text/plain; charset=utf-8", "text/plain; charset=us-ascii", "text/plain"))):
            for k in keys:
                if k in fm:
                    files.append({"url": fm[k], "ext": ext, "size": 0, "name": f"{b['id']}.{ext}"})
                    break
        if files:
            au = ", ".join(a["name"] for a in b.get("authors", []))
            out.append({"title": b["title"][:80], "author": au[:50], "src": "gutenberg", "id": str(b["id"]), "files": files})
    return out


async def search(q):
    async with httpx.AsyncClient(timeout=25, follow_redirects=True, headers={"User-Agent": "SherifNovelsBot/1.0 (https://github.com/mohammed77708/novels-bot) httpx"}) as cl:
        a, g, w = await asyncio.gather(search_ia(cl, q), asyncio.wait_for(search_gut(cl, q), 6), search_wikisource(cl, q), return_exceptions=True)
    ok = lambda x: x if isinstance(x, list) else []
    res = ok(g) + ok(w) + ok(a)
    seen, out = set(), []
    for x in res:
        k = (x["title"].lower(), x["author"].lower())
        if k not in seen:
            seen.add(k)
            out.append(x)
    return out[:30]


async def download(url, ext, name):
    """Returns (bytes, filename)."""
    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as cl:
        r = await cl.get(url)
        r.raise_for_status()
        if len(r.content) > MAX_BYTES:
            raise ValueError("too big")
        return r.content, name if name.lower().endswith(ext) else name + "." + ext
