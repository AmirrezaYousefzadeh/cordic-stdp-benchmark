#!/usr/bin/env python3
"""Citation following on OpenAlex.

Run:  python3 -I scripts/snowball.py seeds.tsv [fwd|back|both]

seeds.tsv: one line per seed:  <label>\t<doi>
For each seed:
  - the OpenAlex record is fetched by DOI (single-record call) -> raw/openalex_work/<label>.json
  - forward:  filter=cites:<id>      -> raw/openalex_cites/<label>.json   (works that cite the seed)
  - backward: filter=cited_by:<id>   -> raw/openalex_refs/<label>.json    (works in the seed's reference list)
One line per call goes to raw/openalex/_calls.tsv.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "/media/amir/CORDIC/survey"
RAW = os.path.join(BASE, "raw")
UA = "literature-survey-script/1.0"


def get(url):
    for attempt in range(6):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                data = r.read()
                hdr = {k.lower(): v for k, v in r.headers.items()}
                time.sleep(1.0)
                return r.status, data, hdr
        except urllib.error.HTTPError as e:
            body = e.read()
            hdr = {k.lower(): v for k, v in e.headers.items()}
            if e.code == 429 or e.code >= 500:
                sys.stderr.write(f"HTTP {e.code}; wait\n")
                time.sleep(20 * (attempt + 1))
                continue
            time.sleep(1.0)
            return e.code, body, hdr
        except Exception as e:
            sys.stderr.write(f"error {e!r}; wait\n")
            time.sleep(10 * (attempt + 1))
    return 0, b"", {}


def log(tag, status, hdr, url):
    with open(os.path.join(RAW, "openalex", "_calls.tsv"), "a", encoding="utf-8") as lg:
        lg.write("\t".join([time.strftime("%Y-%m-%d %H:%M:%S"), tag, str(status),
                            hdr.get("x-ratelimit-credits-used", "?"),
                            hdr.get("x-ratelimit-remaining", "?"), url]) + "\n")


def work(label, doi):
    path = os.path.join(RAW, "openalex_work", label + ".json")
    if os.path.exists(path):
        return json.load(open(path, encoding="utf-8"))
    url = "https://api.openalex.org/works/https://doi.org/" + urllib.parse.quote(doi, safe="/")
    status, data, hdr = get(url)
    log("WORK-" + label, status, hdr, url)
    if status != 200:
        print(f"  {label}: OpenAlex has no record for {doi} (HTTP {status})")
        return None
    obj = json.loads(data.decode("utf-8"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    return obj


def listing(label, wid, kind):
    sub = "openalex_cites" if kind == "fwd" else "openalex_refs"
    flt = ("cites:" if kind == "fwd" else "cited_by:") + wid
    path = os.path.join(RAW, sub, label + ".json")
    if os.path.exists(path):
        return json.load(open(path, encoding="utf-8"))
    results, cursor, count, hdr = [], "*", None, {}
    while cursor:
        url = ("https://api.openalex.org/works?filter=" + flt + "&per-page=200&cursor="
               + urllib.parse.quote(cursor))
        status, data, hdr = get(url)
        log(("CIT-" if kind == "fwd" else "REF-") + label, status, hdr, url)
        if status != 200:
            raise SystemExit(f"HTTP {status} for {flt}: {data[:300]!r}")
        obj = json.loads(data.decode("utf-8"))
        count = obj["meta"]["count"]
        results.extend(obj["results"])
        cursor = obj["meta"].get("next_cursor")
        if not obj["results"] or len(results) >= count:
            break
    out = {"seed": label, "seed_id": wid, "filter": flt, "count": count, "retrieved": len(results),
           "date": time.strftime("%Y-%m-%d"), "results": results}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"  {label}: {kind} count={count} retrieved={len(results)} credits_left={hdr.get('x-ratelimit-remaining')}")
    return out


def main():
    seeds = [l.rstrip("\n").split("\t") for l in open(sys.argv[1], encoding="utf-8") if l.strip() and not l.startswith("#")]
    mode = sys.argv[2] if len(sys.argv) > 2 else "both"
    for label, doi in seeds:
        w = work(label, doi)
        if not w:
            continue
        wid = w["id"].rsplit("/", 1)[-1]
        print(f"{label}\t{wid}\tcited_by={w.get('cited_by_count')}\trefs={w.get('referenced_works_count')}\t{(w.get('title') or '')[:70]}")
        if mode in ("fwd", "both"):
            listing(label, wid, "fwd")
        if mode in ("back", "both"):
            listing(label, wid, "back")


if __name__ == "__main__":
    main()
