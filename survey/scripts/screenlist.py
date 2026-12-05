#!/usr/bin/env python3
"""List the candidates that need manual screening.  Run: python3 -I scripts/screenlist.py [abs]
(a) CORDIC visible in the title or abstract;  (b) hit of an OpenAlex Q-query whose abstract OpenAlex does not deliver."""
import json, os, re, sys
BASE = "/media/amir/CORDIC/survey"
pool = json.load(open(os.path.join(BASE, "raw", "pool.json"), encoding="utf-8"))
held = set()
for l in open(os.path.join(BASE, "raw", "seeds_held.tsv"), encoding="utf-8"):
    if l.strip() and not l.startswith("#"):
        held.add(l.split("\t")[1].strip().lower())
showabs = len(sys.argv) > 1 and sys.argv[1] == "abs"
rows = []
for k, p in pool.items():
    vis = p["cordic_in_title"] or p["cordic_in_abstract"]
    oaq = any(re.match(r"OA-Q\d\d", s) for s in p["sources"])
    if not (vis or oaq):
        continue
    rows.append(p)
rows.sort(key=lambda p: (p["year"] or 0, p["title"]))
print(len(rows), "candidates to screen;", sum(1 for p in rows if p["doi"] in held), "of them held")
for i, p in enumerate(rows):
    flag = ("T" if p["cordic_in_title"] else "-") + ("A" if p["cordic_in_abstract"] else "-") + ("" if p["has_abstract"] else " NOABS")
    srcs = sorted(set(re.sub(r"^(OAcit|OAref)-.*", r"\1", s).replace("OA-", "") for s in p["sources"]))
    print(f"[{i:03d}] {p['year']} | {p['title'][:160]} | {p['venue'][:50]} | {p['doi']} | {flag} | {'HELD ' if p['doi'] in held else ''}{','.join(srcs)}")
    if showabs:
        print("      ABS:", (p["abstract"] or "")[:1500])
