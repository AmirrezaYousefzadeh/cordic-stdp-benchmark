#!/usr/bin/env python3
"""Crossref part of the systematic search.   Run:  python3 -I scripts/run_crossref.py

query.bibliographic=<query>, filter from-pub-date:2008-01-01, the 100 best-ranked records per query.
Crossref ranks by a fuzzy match (records need not contain all words), so the hits are filtered
afterwards for the word CORDIC in the title or the deposited abstract.
Results are cached in raw/crossref_q/<id>.json.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "/media/amir/CORDIC/survey"
OUT = os.path.join(BASE, "raw", "crossref_q")
UA = "literature-survey-script/1.0"

QUERIES = [
    ("C01", "CORDIC spiking neural network"),
    ("C02", "CORDIC spiking neuron"),
    ("C03", "CORDIC neuromorphic"),
    ("C04", "CORDIC STDP"),
    ("C05", "CORDIC spike-timing-dependent plasticity"),
    ("C06", "CORDIC Izhikevich"),
    ("C07", "CORDIC Hodgkin-Huxley"),
    ("C08", "CORDIC adaptive exponential integrate-and-fire"),
    ("C09", "CORDIC FitzHugh-Nagumo"),
    ("C10", "CORDIC Hindmarsh-Rose"),
    ("C11", "CORDIC Morris-Lecar"),
    ("C12", "CORDIC Wilson neuron"),
    ("C13", "CORDIC astrocyte"),
    ("C14", "CORDIC neuron model FPGA"),
    ("C15", "CORDIC leaky integrate-and-fire"),
    ("C16", "CORDIC synapse"),
    ("C17", "CORDIC central pattern generator"),
    ("C18", "CORDIC cerebellar"),
    ("C19", "CORDIC neural population FPGA"),
    ("C20", "multiplierless CORDIC neuron"),
    ("C21", "CORDIC Rulkov neuron"),
    ("C22", "CORDIC memristive neuron"),
    ("C23", "CORDIC neuron digital implementation"),
    ("C24", "CORDIC synaptic plasticity hardware"),
]


def get(url):
    for attempt in range(8):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
                time.sleep(1.0)
                return r.status, data
        except urllib.error.HTTPError as e:
            body = e.read()
            if e.code == 429 or e.code >= 500:
                time.sleep(10 * (attempt + 1))
                continue
            time.sleep(1.0)
            return e.code, body
        except Exception as e:
            sys.stderr.write(f"error {e!r}\n")
            time.sleep(10)
    return 0, b""


def main():
    os.makedirs(OUT, exist_ok=True)
    for qid, q in QUERIES:
        path = os.path.join(OUT, qid + ".json")
        if os.path.exists(path):
            continue
        url = ("https://api.crossref.org/works?rows=100&filter=from-pub-date:2008-01-01&query.bibliographic="
               + urllib.parse.quote(q))
        status, data = get(url)
        if status != 200:
            print(f"{qid} FAILED HTTP {status}")
            continue
        obj = json.loads(data.decode("utf-8"))["message"]
        items = obj.get("items", [])
        out = {"id": qid, "query": q, "total": obj.get("total-results"), "retrieved": len(items),
               "date": time.strftime("%Y-%m-%d"), "url": url, "results": items}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False)
        nc = sum(1 for m in items if "cordic" in (" ".join(m.get("title", [""])) + " " + (m.get("abstract") or "")).lower())
        print(f"{qid} total={obj.get('total-results')} retrieved={len(items)} with_cordic={nc}  {q}", flush=True)


if __name__ == "__main__":
    main()
