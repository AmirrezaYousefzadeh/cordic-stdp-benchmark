#!/usr/bin/env python3
"""Semantic Scholar part of the systematic search.   Run:  python3 -I scripts/run_s2.py

Relevance search (graph/v1/paper/search, limit 100, no API key) for the same query strings as on OpenAlex,
plus Boolean "bulk" queries (graph/v1/paper/search/bulk, year 2008-).
Without a key the service answers HTTP 429 most of the time; the script waits and retries.
Results are cached in raw/s2/<id>.json; one line per successful call goes to raw/s2/_calls.tsv.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "/media/amir/CORDIC/survey"
OUT = os.path.join(BASE, "raw", "s2")
UA = "literature-survey-script/1.0"
FIELDS = "title,year,venue,externalIds,abstract,authors,publicationTypes,openAccessPdf,publicationDate"

QUERIES = [
    ("S01", "CORDIC spiking neural network"),
    ("S02", "CORDIC spiking neuron"),
    ("S03", "CORDIC neuromorphic"),
    ("S04", "CORDIC STDP"),
    ("S05", "CORDIC spike-timing-dependent plasticity"),
    ("S06", "CORDIC Izhikevich"),
    ("S07", "CORDIC Hodgkin-Huxley"),
    ("S08", "CORDIC adaptive exponential integrate-and-fire"),
    ("S09", "CORDIC FitzHugh-Nagumo"),
    ("S10", "CORDIC Hindmarsh-Rose"),
    ("S11", "CORDIC Morris-Lecar"),
    ("S12", "CORDIC Wilson neuron"),
    ("S13", "CORDIC astrocyte"),
    ("S14", "CORDIC neuron model FPGA"),
    ("S15", "CORDIC leaky integrate-and-fire"),
    ("S16", "CORDIC synapse"),
    ("S17", "CORDIC central pattern generator"),
    ("S18", "CORDIC cerebellar"),
    ("S19", "CORDIC neural population FPGA"),
    ("S20", "multiplierless CORDIC neuron"),
    ("S21", "CORDIC Rulkov neuron"),
    ("S22", "CORDIC memristive neuron"),
    ("S23", "CORDIC neuron digital implementation"),
    ("S24", "CORDIC synaptic plasticity hardware"),
]

HW = '(fpga | vlsi | asic | multiplierless | "field programmable" | verilog | "hardware implementation" | "digital implementation" | "digital hardware" | "digital realization" | "digital design")'
BULK = [
    ("SB1", 'cordic + (spiking | neuromorphic | stdp | izhikevich | hodgkin | "integrate and fire" | fitzhugh | '
            'hindmarsh | "morris lecar" | rulkov | astrocyte | synapse | synaptic | plasticity | neuron | neurons | neuronal) + ' + HW),
    ("SB2", '"coordinate rotation digital computer" + (spiking | neuromorphic | neuron | neurons | neuronal | synapse | synaptic | stdp)'),
]


def get(url, tries=60):
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                data = r.read()
                time.sleep(3.0)
                return r.status, data
        except urllib.error.HTTPError as e:
            body = e.read()
            if e.code == 429 or e.code >= 500:
                time.sleep(min(60, 6 + 3 * attempt))
                continue
            time.sleep(3.0)
            return e.code, body
        except Exception as e:
            sys.stderr.write(f"error {e!r}\n")
            time.sleep(15)
    return 429, b""


def log(qid, n, url):
    with open(os.path.join(OUT, "_calls.tsv"), "a", encoding="utf-8") as lg:
        lg.write("\t".join([time.strftime("%Y-%m-%d %H:%M:%S"), qid, str(n), url]) + "\n")


def relevance(qid, query):
    path = os.path.join(OUT, qid + ".json")
    if os.path.exists(path):
        return
    url = ("https://api.semanticscholar.org/graph/v1/paper/search?query=%s&fields=%s&limit=100"
           % (urllib.parse.quote(query), FIELDS))
    status, data = get(url)
    if status != 200:
        print(f"{qid} FAILED HTTP {status}", flush=True)
        return
    obj = json.loads(data.decode("utf-8"))
    res = obj.get("data") or []
    out = {"id": qid, "endpoint": "paper/search", "query": query, "total": obj.get("total"),
           "retrieved": len(res), "date": time.strftime("%Y-%m-%d"), "results": res}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    log(qid, len(res), url)
    print(f"{qid} total={obj.get('total')} retrieved={len(res)}  {query}", flush=True)


def bulk(qid, query, maxres=5000):
    path = os.path.join(OUT, qid + ".json")
    if os.path.exists(path):
        return
    results, token, total = [], None, None
    while True:
        url = ("https://api.semanticscholar.org/graph/v1/paper/search/bulk?query=%s&fields=%s&year=2008-"
               % (urllib.parse.quote(query), FIELDS))
        if token:
            url += "&token=" + urllib.parse.quote(token)
        status, data = get(url)
        if status != 200:
            print(f"{qid} FAILED HTTP {status}: {data[:200]!r}", flush=True)
            return
        obj = json.loads(data.decode("utf-8"))
        total = obj.get("total")
        res = obj.get("data") or []
        results.extend(res)
        log(qid, len(res), url)
        token = obj.get("token")
        if not token or not res or len(results) >= maxres:
            break
    out = {"id": qid, "endpoint": "paper/search/bulk", "query": query, "total": total,
           "retrieved": len(results), "date": time.strftime("%Y-%m-%d"), "results": results}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"{qid} total={total} retrieved={len(results)}  {query[:80]}", flush=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    for qid, q in BULK:
        bulk(qid, q)
    for qid, q in QUERIES:
        relevance(qid, q)
    print("done", flush=True)


if __name__ == "__main__":
    main()
