#!/usr/bin/env python3
"""Merge all raw search results into one candidate pool (raw/pool.json).

Run:  python3 -I scripts/pool.py            (build / refresh)
      python3 -I scripts/pool.py list [flt] (print one line per candidate)
Sources read:
  raw/openalex/Q*.json            OpenAlex title/abstract queries
  raw/openalex_cites/*.json       OpenAlex forward citations of seed works
  raw/openalex_refs/*.json        OpenAlex reference lists of seed works
  raw/s2/*.json                   Semantic Scholar searches
  raw/crossref_q/*.json           Crossref bibliographic queries
A candidate is identified by its DOI (lower case) when it has one, otherwise by the source id.
"""
import glob
import json
import os
import re
import sys

BASE = "/media/amir/CORDIC/survey"
RAW = os.path.join(BASE, "raw")


def rebuild_abstract(inv):
    if not inv:
        return ""
    pos = []
    for w, idxs in inv.items():
        for i in idxs:
            pos.append((i, w))
    pos.sort()
    return " ".join(w for _, w in pos)


def norm_title(t):
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def strip_tags(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", s).strip()


CORDIC_RE = re.compile(r"cordic|co-?ordinate[\s-]+rotation(al)?[\s-]+digital[\s-]+computer", re.I)


def add(pool, key, rec, source):
    if key not in pool:
        pool[key] = {"key": key, "doi": rec.get("doi", ""), "title": rec.get("title", ""),
                     "year": rec.get("year"), "venue": rec.get("venue", ""), "type": rec.get("type", ""),
                     "authors": rec.get("authors", []), "abstract": rec.get("abstract", ""),
                     "abstract_source": rec.get("abstract_source", "") if rec.get("abstract") else "",
                     "oa_url": rec.get("oa_url"), "oa_status": rec.get("oa_status"),
                     "openalex_id": rec.get("openalex_id", ""), "s2_id": rec.get("s2_id", ""),
                     "sources": []}
    p = pool[key]
    if source not in p["sources"]:
        p["sources"].append(source)
    # fill gaps
    for f in ("title", "year", "venue", "type", "oa_url", "oa_status", "openalex_id", "s2_id", "doi"):
        if not p.get(f) and rec.get(f):
            p[f] = rec[f]
    if not p.get("authors") and rec.get("authors"):
        p["authors"] = rec["authors"]
    if rec.get("abstract") and len(rec["abstract"]) > len(p.get("abstract") or ""):
        p["abstract"] = rec["abstract"]
        p["abstract_source"] = rec.get("abstract_source", "")


def from_openalex(w):
    loc = w.get("primary_location") or {}
    src = loc.get("source") or {}
    return {
        "openalex_id": (w.get("id") or "").rsplit("/", 1)[-1],
        "doi": (w.get("doi") or "").replace("https://doi.org/", "").lower(),
        "title": strip_tags(w.get("title") or w.get("display_name") or ""),
        "year": w.get("publication_year"),
        "venue": src.get("display_name") or "",
        "type": w.get("type") or "",
        "authors": [a.get("author", {}).get("display_name", "") for a in w.get("authorships", [])],
        "abstract": rebuild_abstract(w.get("abstract_inverted_index")),
        "abstract_source": "openalex",
        "oa_url": (w.get("open_access") or {}).get("oa_url"),
        "oa_status": (w.get("open_access") or {}).get("oa_status"),
    }


def from_s2(p):
    ext = p.get("externalIds") or {}
    return {
        "s2_id": p.get("paperId") or "",
        "doi": (ext.get("DOI") or "").lower(),
        "title": strip_tags(p.get("title") or ""),
        "year": p.get("year"),
        "venue": p.get("venue") or "",
        "type": ",".join(p.get("publicationTypes") or []),
        "authors": [a.get("name", "") for a in (p.get("authors") or [])],
        "abstract": strip_tags(p.get("abstract") or ""),
        "abstract_source": "semanticscholar",
        "oa_url": (p.get("openAccessPdf") or {}).get("url") or None,
    }


def from_crossref(m):
    def name(a):
        if "family" in a:
            return (a.get("given", "") + " " + a["family"]).strip()
        return a.get("name", "?")
    y = None
    for k in ("published-print", "published", "issued", "published-online"):
        dp = (m.get(k) or {}).get("date-parts", [[None]])[0]
        if dp and dp[0]:
            y = dp[0]
            break
    return {
        "doi": (m.get("DOI") or "").lower(),
        "title": strip_tags(" ".join(m.get("title", [""]))),
        "year": y,
        "venue": strip_tags(" ".join(m.get("container-title", [""]))),
        "type": m.get("type") or "",
        "authors": [name(a) for a in m.get("author", [])],
        "abstract": strip_tags(m.get("abstract") or ""),
        "abstract_source": "crossref",
    }


def build():
    pool = {}
    title_index = {}

    def key_for(rec, fallback):
        if rec.get("doi"):
            return rec["doi"]
        nt = norm_title(rec.get("title"))
        if nt in title_index:
            return title_index[nt]
        return fallback

    def register(rec, fallback, source):
        k = key_for(rec, fallback)
        nt = norm_title(rec.get("title"))
        # a DOI-less record with the same title as a DOI record is merged into the DOI record
        if nt and nt not in title_index:
            title_index[nt] = k
        add(pool, k, rec, source)

    for path in sorted(glob.glob(os.path.join(RAW, "openalex", "Q*.json"))):
        o = json.load(open(path, encoding="utf-8"))
        for w in o["results"]:
            rec = from_openalex(w)
            register(rec, "openalex:" + rec["openalex_id"], "OA-" + o["id"])
    for sub, tag in (("openalex_cites", "OAcit"), ("openalex_refs", "OAref")):
        for path in sorted(glob.glob(os.path.join(RAW, sub, "*.json"))):
            o = json.load(open(path, encoding="utf-8"))
            seed = o.get("seed") or os.path.basename(path).split(".")[0]
            for w in o["results"]:
                rec = from_openalex(w)
                register(rec, "openalex:" + rec["openalex_id"], f"{tag}-{seed}")
    for path in sorted(glob.glob(os.path.join(RAW, "s2", "*.json"))):
        o = json.load(open(path, encoding="utf-8"))
        for p in o["results"]:
            rec = from_s2(p)
            register(rec, "s2:" + rec["s2_id"], "S2-" + o.get("id", "?"))
    for path in sorted(glob.glob(os.path.join(RAW, "crossref_q", "*.json"))):
        o = json.load(open(path, encoding="utf-8"))
        for m in o["results"]:
            rec = from_crossref(m)
            register(rec, "crossref:" + rec["doi"], "CR-" + o.get("id", "?"))
    for p in pool.values():
        text = (p["title"] or "") + " || " + (p["abstract"] or "")
        p["cordic_in_title"] = bool(CORDIC_RE.search(p["title"] or ""))
        p["cordic_in_abstract"] = bool(CORDIC_RE.search(p["abstract"] or ""))
        p["has_abstract"] = bool(p["abstract"])
    with open(os.path.join(RAW, "pool.json"), "w", encoding="utf-8") as f:
        json.dump(pool, f, ensure_ascii=False, indent=0)
    return pool


def main():
    pool = build()
    n = len(pool)
    nc = sum(1 for p in pool.values() if p["cordic_in_title"] or p["cordic_in_abstract"])
    print(f"pool: {n} unique records; {nc} with CORDIC in title or abstract")
    if len(sys.argv) > 1 and sys.argv[1] == "list":
        flt = sys.argv[2] if len(sys.argv) > 2 else ""
        for k, p in sorted(pool.items(), key=lambda kv: (kv[1]["year"] or 0, kv[1]["title"])):
            if flt == "cordic" and not (p["cordic_in_title"] or p["cordic_in_abstract"]):
                continue
            print(f"{p['year']} | {p['title'][:150]} | {p['venue'][:45]} | {p['doi']} | "
                  f"{'T' if p['cordic_in_title'] else '-'}{'A' if p['cordic_in_abstract'] else '-'}"
                  f"{'' if p['has_abstract'] else ' NOABS'} | {','.join(s.replace('OA-','') for s in p['sources'])}")


if __name__ == "__main__":
    main()
