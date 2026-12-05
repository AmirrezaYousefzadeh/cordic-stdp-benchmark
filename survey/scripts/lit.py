#!/usr/bin/env python3
"""Small helper for the literature search of the CORDIC-in-SNN survey.

Run with:  python3 -I scripts/lit.py <command> ...

All network responses are cached on disk (raw/ and evidence/), so a re-run does not
query the databases again.  No personal data is sent: generic User-Agent, no mailto.

Commands
  crossref-doi DOI [DOI ...]          raw Crossref record -> evidence/<doi with / replaced by _>.json
  crossref-search "text" [rows]       Crossref bibliographic search -> raw/crossref_search/
  openalex-search "query" [max]       OpenAlex search=  (from 2008-01-01) -> raw/openalex/
  openalex-cites  WID                 works citing WID -> raw/openalex_cites/
  openalex-work   DOI|WID             single OpenAlex record -> raw/openalex_work/
  s2-search "query" [max]             Semantic Scholar relevance search -> raw/s2/
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "/media/amir/CORDIC/survey"
UA = "literature-survey-script/1.0"
SLEEP = 1.0
FROM_DATE = "2008-01-01"


def slug(text, n=80):
    s = re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")[:n]
    h = hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
    return f"{s}_{h}"


def doi_file(doi):
    """evidence file name: slashes replaced by '_', other unsafe characters by '-'."""
    d = doi.strip().lower()
    d = d.replace("/", "_")
    d = re.sub(r"[^a-z0-9._()\-]", "-", d)
    return os.path.join(BASE, "evidence", d + ".json")


def http_get(url, tries=8, accept="application/json"):
    """GET with polite sleep and retry on 429/5xx. Returns (status, bytes)."""
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
                time.sleep(SLEEP)
                return r.status, data
        except urllib.error.HTTPError as e:
            last = e.code
            body = b""
            try:
                body = e.read()
            except Exception:
                pass
            if e.code == 404:
                time.sleep(SLEEP)
                return 404, body
            if e.code == 429 or 500 <= e.code < 600:
                wait = min(120, 5 * (attempt + 1) ** 2)
                sys.stderr.write(f"  HTTP {e.code}, wait {wait}s ({url[:90]})\n")
                time.sleep(wait)
                continue
            time.sleep(SLEEP)
            return e.code, body
        except Exception as e:  # network error
            last = repr(e)
            wait = min(60, 5 * (attempt + 1))
            sys.stderr.write(f"  error {last}, wait {wait}s\n")
            time.sleep(wait)
    return (last if isinstance(last, int) else 0), b""


def cached_json(path, url, force=False):
    if os.path.exists(path) and not force:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    status, data = http_get(url)
    if status != 200:
        return {"_http_status": status, "_url": url}
    obj = json.loads(data.decode("utf-8"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    return obj


# ---------------------------------------------------------------- Crossref
def crossref_doi(doi, force=False):
    path = doi_file(doi)
    url = "https://api.crossref.org/works/" + urllib.parse.quote(doi.strip(), safe="/")
    obj = cached_json(path, url, force)
    return obj


def crossref_search(text, rows=5, extra=""):
    path = os.path.join(BASE, "raw", "crossref_search", slug(text + extra) + ".json")
    url = ("https://api.crossref.org/works?rows=%d&query.bibliographic=%s%s"
           % (rows, urllib.parse.quote(text), extra))
    return cached_json(path, url)


def cr_summary(m):
    """One-line summary of a Crossref 'message'."""
    def name(a):
        if "family" in a:
            return (a.get("given", "") + " " + a["family"]).strip()
        return a.get("name", "?")
    au = [name(a) for a in m.get("author", [])]
    title = " ".join(m.get("title", [""]))
    cont = " ".join(m.get("container-title", [""]))
    def dp(k):
        v = m.get(k, {}).get("date-parts", [[None]])[0]
        return "-".join(str(x) for x in v if x is not None)
    return {
        "doi": m.get("DOI"), "type": m.get("type"), "title": title, "authors": au,
        "container": cont, "volume": m.get("volume"), "issue": m.get("issue"),
        "page": m.get("page"), "article-number": m.get("article-number"),
        "published": dp("published"), "print": dp("published-print"),
        "online": dp("published-online"), "issued": dp("issued"),
        "publisher": m.get("publisher"),
    }


# ---------------------------------------------------------------- OpenAlex
def rebuild_abstract(inv):
    if not inv:
        return ""
    pos = []
    for w, idxs in inv.items():
        for i in idxs:
            pos.append((i, w))
    pos.sort()
    return " ".join(w for _, w in pos)


def openalex_search(query, maxres=200, from_date=FROM_DATE, tag=""):
    """search= query, sorted by relevance, cursor paging; returns dict(meta, results)."""
    path = os.path.join(BASE, "raw", "openalex", slug(query + tag) + ".json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    results, cursor, count = [], "*", None
    while cursor and len(results) < maxres:
        flt = ("&filter=from_publication_date:%s" % from_date) if from_date else ""
        url = ("https://api.openalex.org/works?search=%s&per-page=50%s&cursor=%s"
               % (urllib.parse.quote(query), flt, urllib.parse.quote(cursor)))
        status, data = http_get(url)
        if status != 200:
            raise SystemExit(f"OpenAlex HTTP {status} for {query!r}")
        obj = json.loads(data.decode("utf-8"))
        count = obj["meta"]["count"]
        results.extend(obj["results"])
        cursor = obj["meta"].get("next_cursor")
        if not obj["results"]:
            break
    out = {"query": query, "from_date": from_date, "count": count,
           "retrieved": len(results), "date": time.strftime("%Y-%m-%d"), "results": results}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    return out


def openalex_filter(flt, tag, maxres=2000, subdir="openalex_filter"):
    """generic filter= listing with cursor paging."""
    path = os.path.join(BASE, "raw", subdir, slug(tag) + ".json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    results, cursor, count = [], "*", None
    while cursor and len(results) < maxres:
        url = ("https://api.openalex.org/works?filter=%s&per-page=100&cursor=%s"
               % (urllib.parse.quote(flt, safe=":,|.+-"), urllib.parse.quote(cursor)))
        status, data = http_get(url)
        if status != 200:
            raise SystemExit(f"OpenAlex HTTP {status} for filter {flt!r}: {data[:300]!r}")
        obj = json.loads(data.decode("utf-8"))
        count = obj["meta"]["count"]
        results.extend(obj["results"])
        cursor = obj["meta"].get("next_cursor")
        if not obj["results"]:
            break
    out = {"filter": flt, "count": count, "retrieved": len(results),
           "date": time.strftime("%Y-%m-%d"), "results": results}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    return out


def openalex_work(ident):
    ident = ident.strip()
    if ident.lower().startswith("10."):
        key = "https://doi.org/" + ident
    else:
        key = ident
    path = os.path.join(BASE, "raw", "openalex_work", slug(ident) + ".json")
    url = "https://api.openalex.org/works/" + urllib.parse.quote(key, safe=":/")
    return cached_json(path, url)


def oa_summary(w):
    loc = w.get("primary_location") or {}
    src = (loc.get("source") or {})
    return {
        "id": (w.get("id") or "").rsplit("/", 1)[-1],
        "doi": (w.get("doi") or "").replace("https://doi.org/", "").lower(),
        "title": w.get("title") or w.get("display_name") or "",
        "year": w.get("publication_year"),
        "venue": src.get("display_name") or "",
        "type": w.get("type"),
        "authors": [a.get("author", {}).get("display_name", "") for a in w.get("authorships", [])],
        "abstract": rebuild_abstract(w.get("abstract_inverted_index")),
        "oa_url": (w.get("open_access") or {}).get("oa_url"),
        "is_oa": (w.get("open_access") or {}).get("is_oa"),
        "oa_status": (w.get("open_access") or {}).get("oa_status"),
        "cited_by": w.get("cited_by_count"),
    }


# ---------------------------------------------------------------- Semantic Scholar
S2_FIELDS = "title,year,venue,externalIds,abstract,authors,publicationTypes,openAccessPdf,publicationDate"


def s2_search(query, maxres=100, tag=""):
    path = os.path.join(BASE, "raw", "s2", slug(query + tag) + ".json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    results, offset, total = [], 0, None
    while offset < maxres:
        lim = min(100, maxres - offset)
        url = ("https://api.semanticscholar.org/graph/v1/paper/search?query=%s&fields=%s&limit=%d&offset=%d"
               % (urllib.parse.quote(query), S2_FIELDS, lim, offset))
        status, data = http_get(url, tries=12)
        if status != 200:
            raise SystemExit(f"S2 HTTP {status} for {query!r}")
        obj = json.loads(data.decode("utf-8"))
        total = obj.get("total", 0)
        batch = obj.get("data", []) or []
        results.extend(batch)
        if "next" not in obj or not batch:
            break
        offset = obj["next"]
    out = {"query": query, "total": total, "retrieved": len(results),
           "date": time.strftime("%Y-%m-%d"), "results": results}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    return out


def s2_summary(p):
    ext = p.get("externalIds") or {}
    return {
        "id": p.get("paperId"),
        "doi": (ext.get("DOI") or "").lower(),
        "title": p.get("title") or "",
        "year": p.get("year"),
        "venue": p.get("venue") or "",
        "authors": [a.get("name", "") for a in (p.get("authors") or [])],
        "abstract": p.get("abstract") or "",
        "oa_url": (p.get("openAccessPdf") or {}).get("url"),
    }


# ---------------------------------------------------------------- CLI
def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return
    cmd = argv[1]
    if cmd == "crossref-doi":
        for doi in argv[2:]:
            obj = crossref_doi(doi)
            if "message" in obj:
                print(json.dumps(cr_summary(obj["message"]), ensure_ascii=False))
            else:
                print(json.dumps({"doi": doi, "error": obj}, ensure_ascii=False))
    elif cmd == "crossref-search":
        rows = int(argv[3]) if len(argv) > 3 else 5
        obj = crossref_search(argv[2], rows)
        for it in obj.get("message", {}).get("items", []):
            s = cr_summary(it)
            print(json.dumps(s, ensure_ascii=False))
    elif cmd == "openalex-search":
        mx = int(argv[3]) if len(argv) > 3 else 200
        out = openalex_search(argv[2], mx)
        print("count", out["count"], "retrieved", out["retrieved"])
        for w in out["results"][:30]:
            s = oa_summary(w)
            print(s["year"], "|", s["title"][:110], "|", s["venue"][:40], "|", s["doi"])
    elif cmd == "openalex-work":
        obj = openalex_work(argv[2])
        if "id" in obj:
            print(json.dumps(oa_summary(obj), ensure_ascii=False, indent=1))
        else:
            print(obj)
    elif cmd == "openalex-cites":
        wid = argv[2]
        out = openalex_filter("cites:" + wid, "cites_" + wid, subdir="openalex_cites")
        print("count", out["count"], "retrieved", out["retrieved"])
    elif cmd == "s2-search":
        mx = int(argv[3]) if len(argv) > 3 else 100
        out = s2_search(argv[2], mx)
        print("total", out["total"], "retrieved", out["retrieved"])
        for p in out["results"][:30]:
            s = s2_summary(p)
            print(s["year"], "|", s["title"][:110], "|", s["venue"][:40], "|", s["doi"])
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
