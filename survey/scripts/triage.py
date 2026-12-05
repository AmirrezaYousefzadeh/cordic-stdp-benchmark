#!/usr/bin/env python3
"""Keyword triage of the screening list.  Run: python3 -I scripts/triage.py S|N [abs]
S = candidates with a spiking/biological-neuron keyword in title or abstract (read one by one)
N = the rest (titles are skimmed)"""
import json, os, re, sys
BASE = "/media/amir/CORDIC/survey"
pool = json.load(open(os.path.join(BASE, "raw", "pool.json"), encoding="utf-8"))
held = set(l.split("\t")[1].strip().lower() for l in open(os.path.join(BASE, "raw", "seeds_held.tsv"), encoding="utf-8") if l.strip() and not l.startswith("#"))
KW = re.compile(r"spik|neuromorphic|stdp|plasticity|synap|izhikevich|hodgkin|huxley|integrate[- ]and[- ]fire|\bLIF\b|adex|fitz-?hugh|nagumo|hindmarsh|morris|wilson|rulkov|astrocyt|glia|neuron|neuronal|bursting|membrane|ion channel|central pattern|\bCPG\b|cerebell|purkinje|cortical|cortex|hippocamp|retina|cochlea|pacemaker|cardiac|neural engineering|brain|bio-?inspired|biolog|neuroprosth|biomimetic|neuro", re.I)
which = sys.argv[1]
showabs = len(sys.argv) > 2
rows = []
for k, p in pool.items():
    vis = p["cordic_in_title"] or p["cordic_in_abstract"]
    oaq = any(re.match(r"OA-Q\d\d", s) for s in p["sources"])
    if not (vis or oaq):
        continue
    text = (p["title"] or "") + " " + (p["abstract"] or "")
    grp = "S" if KW.search(text) else "N"
    if grp == which:
        rows.append(p)
rows.sort(key=lambda p: (p["year"] or 0, p["title"]))
print(len(rows), "candidates in group", which)
for i, p in enumerate(rows):
    flag = ("T" if p["cordic_in_title"] else "-") + ("A" if p["cordic_in_abstract"] else "-") + ("" if p["has_abstract"] else " NOABS")
    srcs = sorted(set(re.sub(r"^(OAcit|OAref)-.*", r"\1", s).replace("OA-", "") for s in p["sources"]))
    print(f"[{which}{i:03d}] {p['year']} | {p['title'][:170]} | {p['venue'][:50]} | {p['doi'] or p['key']} | {flag} | {'HELD ' if p['doi'] in held else ''}{','.join(srcs)[:60]}")
    if showabs and p["abstract"]:
        print("      ABS(" + p["abstract_source"] + "):", p["abstract"][:1300])
