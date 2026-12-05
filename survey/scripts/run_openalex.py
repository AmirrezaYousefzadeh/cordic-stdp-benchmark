#!/usr/bin/env python3
"""OpenAlex part of the systematic search.   Run:  python3 -I scripts/run_openalex.py [first] [last]

Every query is
    filter = title_and_abstract.search.exact:<CORDIC term>,
             title_and_abstract.search:<topic terms>,
             from_publication_date:2008-01-01
i.e. the word "cordic" must occur literally (no stemming) in the title or abstract, and the topic words
(stemmed, all of them, or a Boolean expression) must occur in the title or abstract.
The plain `search=` parameter was not used because OpenAlex stems "CORDIC" to "cord" there
(30 726 hits for "CORDIC spiking neural network", most of them on the spinal cord).

Results are cached in raw/openalex/NN_<slug>.json; one line per call goes to raw/openalex/_calls.tsv.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

BASE = "/media/amir/CORDIC/survey"
OUT = os.path.join(BASE, "raw", "openalex")
UA = "literature-survey-script/1.0"
FROM = "2008-01-01"
CORDIC = "cordic"

# (id, label as it goes into the log, topic expression for title_and_abstract.search)
QUERIES = [
    # --- the 20 queries of the task description
    ("Q01", "CORDIC spiking neural network", "spiking neural network"),
    ("Q02", "CORDIC spiking neuron", "spiking neuron"),
    ("Q03", "CORDIC neuromorphic", "neuromorphic"),
    ("Q04", "CORDIC STDP", "STDP"),
    ("Q05", "CORDIC spike-timing-dependent plasticity", "spike timing dependent plasticity"),
    ("Q06", "CORDIC Izhikevich", "Izhikevich"),
    ("Q07", "CORDIC Hodgkin-Huxley", "Hodgkin Huxley"),
    ("Q08", "CORDIC adaptive exponential integrate-and-fire", "adaptive exponential integrate and fire"),
    ("Q09", "CORDIC FitzHugh-Nagumo", "FitzHugh Nagumo"),
    ("Q10", "CORDIC Hindmarsh-Rose", "Hindmarsh Rose"),
    ("Q11", "CORDIC Morris-Lecar", "Morris Lecar"),
    ("Q12", "CORDIC Wilson neuron", "Wilson neuron"),
    ("Q13", "CORDIC astrocyte", "astrocyte"),
    ("Q14", "CORDIC neuron model FPGA", "neuron model FPGA"),
    ("Q15", "CORDIC leaky integrate-and-fire", "leaky integrate and fire"),
    ("Q16", "CORDIC synapse", "synapse"),
    ("Q17", "CORDIC central pattern generator", "central pattern generator"),
    ("Q18", "CORDIC cerebellar", "cerebellar"),
    ("Q19", "CORDIC neural population FPGA", "neural population FPGA"),
    ("Q20", "multiplierless CORDIC neuron", "multiplierless neuron"),
    # --- additional topic queries
    ("Q21", "CORDIC Rulkov", "Rulkov"),
    ("Q22", "CORDIC memristive / memristor", "memristive OR memristor"),
    ("Q23", "CORDIC glia / glial / neuro-glial", "glia OR glial OR neuroglial"),
    ("Q24", "CORDIC bursting", "bursting"),
    ("Q25", "CORDIC retina / retinal", "retina OR retinal"),
    ("Q26", "CORDIC hippocampus / hippocampal", "hippocampus OR hippocampal"),
    ("Q27", "CORDIC integrate-and-fire", "integrate and fire"),
    ("Q28", "CORDIC synaptic / plasticity", "synaptic OR plasticity"),
    ("Q29", "CORDIC spike", "spike"),
    ("Q30", "CORDIC biological / bio-inspired / brain-inspired / biomimetic",
     "biological OR biologically OR bioinspired OR \"bio-inspired\" OR \"brain-inspired\" OR biomimetic"),
    ("Q31", "CORDIC thalamic / basal ganglia / cortical / Purkinje",
     "thalamic OR thalamocortical OR \"basal ganglia\" OR cortical OR Purkinje OR cerebellum"),
    # --- supersets (catch-all sweeps)
    ("Q32", "CORDIC neuron (superset)", "neuron"),
    ("Q33", "CORDIC neuronal / neurons / neural oscillator etc. (superset 'neuronal OR neurons')", "neuronal OR neurons"),
    ("Q34", "CORDIC neural (superset; also returns the non-spiking neural-network field)", "neural"),
]

# the long form without the acronym
EXTRA = [
    ("Q35", "\"coordinate rotation digital computer\" + (neuron OR spiking OR neuromorphic OR synapse OR synaptic)",
     None),
]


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
            return e.code, body, hdr
    return 0, b"", {}


def run(qid, label, flt):
    path = os.path.join(OUT, qid + ".json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            o = json.load(f)
        print(f"{qid} cached  count={o['count']} retrieved={o['retrieved']}  {label}")
        return o
    results, cursor, count, calls = [], "*", None, 0
    while cursor:
        url = ("https://api.openalex.org/works?filter=" + urllib.parse.quote(flt, safe=":,.")
               + "&per-page=200&cursor=" + urllib.parse.quote(cursor))
        status, data, hdr = get(url)
        calls += 1
        with open(os.path.join(OUT, "_calls.tsv"), "a", encoding="utf-8") as lg:
            lg.write("\t".join([time.strftime("%Y-%m-%d %H:%M:%S"), qid, str(status),
                                hdr.get("x-ratelimit-credits-used", "?"),
                                hdr.get("x-ratelimit-remaining", "?"), url]) + "\n")
        if status != 200:
            print(f"{qid} HTTP {status}: {data[:400]!r}")
            raise SystemExit(1)
        obj = json.loads(data.decode("utf-8"))
        count = obj["meta"]["count"]
        results.extend(obj["results"])
        cursor = obj["meta"].get("next_cursor")
        if not obj["results"] or len(results) >= count:
            break
        if len(results) >= 2000:
            break
    out = {"id": qid, "label": label, "filter": flt, "count": count, "retrieved": len(results),
           "calls": calls, "date": time.strftime("%Y-%m-%d"), "results": results}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"{qid} fetched count={count} retrieved={len(results)} calls={calls} "
          f"credits_left={hdr.get('x-ratelimit-remaining')}  {label}")
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    first = sys.argv[1] if len(sys.argv) > 1 else "Q01"
    last = sys.argv[2] if len(sys.argv) > 2 else "Q99"
    for qid, label, topic in QUERIES:
        if not (first <= qid <= last):
            continue
        flt = (f"title_and_abstract.search.exact:{CORDIC},title_and_abstract.search:{topic},"
               f"from_publication_date:{FROM}")
        run(qid, label, flt)
    for qid, label, _ in EXTRA:
        if not (first <= qid <= last):
            continue
        flt = ("title_and_abstract.search:\"coordinate rotation digital computer\" "
               "(neuron OR spiking OR neuromorphic OR synapse OR synaptic),"
               f"from_publication_date:{FROM}")
        run(qid, label, flt)


if __name__ == "__main__":
    main()
