#!/usr/bin/env python3
"""Write survey/search_log.md and survey/additional_works.md from the saved data.
Run (after make_tables.py):  python3 -I scripts/make_log.py
All numbers are computed from raw/query_stats.json, raw/tables.json and the raw result files."""
import csv
import glob
import json
import os
import re

BASE = "/media/amir/CORDIC/survey"
RAW = os.path.join(BASE, "raw")
st = json.load(open(os.path.join(RAW, "query_stats.json"), encoding="utf-8"))
tb = json.load(open(os.path.join(RAW, "tables.json"), encoding="utf-8"))
rows, adj, held = tb["rows"], tb["adjacent"], tb["held"]
pool = st["pool"]
DATE = "2026-12-04"


def md_table(header, lines):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    for l in lines:
        out.append("| " + " | ".join(str(x).replace("|", "/").replace("\n", " ") for x in l) + " |")
    return "\n".join(out)


def topic(flt):
    m = re.search(r"title_and_abstract\.search:(.*?),from_publication_date", flt)
    return m.group(1) if m else flt


# ---- channel statistics for the new works
def channels(r):
    f = r["found_by"].split(";")
    return {"openalex": any(re.match(r"Q\d\d$", x) for x in f), "s2": any(x.startswith("S2-") for x in f),
            "crossref": any(x.startswith("CR-") for x in f), "cit": "OAcit" in f, "ref": "OAref" in f}


ch = [channels(r) for r in rows]
n_oa = sum(c["openalex"] for c in ch)
n_s2 = sum(c["s2"] for c in ch)
n_cr = sum(c["crossref"] for c in ch)
n_cit = sum(c["cit"] or c["ref"] for c in ch)
only_other = [r["key"] for r, c in zip(rows, ch) if not c["openalex"]]

oa_q = [q for q in st["openalex"] if q["id"].startswith("Q")]
oa_f = []
for qid in ("F01", "F02"):
    p = os.path.join(RAW, "openalex", qid + ".json")
    if os.path.exists(p):
        o = json.load(open(p, encoding="utf-8"))
        oa_f.append((qid, o["label"], o["filter"], o["count"], o["retrieved"]))
calls = [l.rstrip("\n").split("\t") for l in open(os.path.join(RAW, "openalex", "_calls.tsv"), encoding="utf-8")]
credits_logged = sum(int(c[3]) for c in calls if len(c) > 3 and c[3].isdigit())
s2_done = {q["id"] for q in st["s2"]}
S2_ALL = [("S%02d" % i) for i in range(1, 25)]
s2_failed = [q for q in S2_ALL if q not in s2_done]
ft_rows = list(csv.DictReader(open(os.path.join(BASE, "fulltext_mentions.csv"), encoding="utf-8"))) if os.path.exists(os.path.join(BASE, "fulltext_mentions.csv")) else []
ft_unscreened = [r for r in ft_rows if r["status"].startswith("not screened")]

L = []
L.append("# Search log: CORDIC in spiking-neural-network and neuromorphic hardware\n")
L.append(f"All searches were run on **{DATE}** with the scripts in `survey/scripts/`. Every raw answer of the databases is kept in "
         "`survey/raw/`, and the Crossref record of every DOI we rely on is in `survey/evidence/`. "
         "All numbers below are computed from these files by `scripts/make_tables.py` and `scripts/make_log.py`.\n")
L.append("## 1. Databases and query forms\n")
L.append("**OpenAlex** (`api.openalex.org/works`, no API key). Query form:\n")
L.append("```\nfilter=title_and_abstract.search.exact:cordic,title_and_abstract.search:<topic words>,from_publication_date:2008-01-01\n```\n")
L.append("The word *cordic* must occur literally in the title or abstract. The topic words are stemmed and all of them must occur in the "
         "title or abstract (a Boolean expression where shown). All hits of every query were retrieved (page size 200), so nothing was cut off by ranking.\n")
L.append("The plain `search=` parameter was tried first and dropped. OpenAlex stems *CORDIC* to *cord* and searches the full text there: "
         "`search=CORDIC spiking neural network` returned 30 726 works since 2008, mostly on the spinal cord, and "
         "`title_and_abstract.search:cordic` returned 321 397. The exact form returns 2 563 works since 2008 with *cordic* in the title or abstract.\n")
L.append("**Semantic Scholar** (`api.semanticscholar.org/graph/v1`, no API key). (a) `paper/search` (relevance ranking, the 100 best-ranked records) with the query strings of the task; "
         "(b) two Boolean `paper/search/bulk` queries (year 2008-), all hits retrieved. Semantic Scholar also stems *CORDIC* to *cord*, so its totals are large and "
         "the records were filtered afterwards for the word CORDIC in the title or abstract. Without a key the service answered HTTP 429 most of the time; the script retried.\n")
if s2_failed:
    L.append(f"Relevance queries that could not be completed because of the rate limit: {', '.join(s2_failed)} (see the table).\n")
L.append("**Crossref** (`api.crossref.org/works`, public pool). `query.bibliographic=<query>`, `filter=from-pub-date:2008-01-01`, the 100 best-ranked records. "
         "Crossref ranks by a fuzzy match, so the totals are not meaningful; the records were filtered afterwards for the word CORDIC in the title or deposited abstract.\n")
L.append("**Citation following** (OpenAlex). For each of the 21 held application papers (the task asked for Heidarpur 2019 and Wu 2021; all 21 were done): "
         "all citing works (`filter=cites:<id>`) and all works in its reference list (`filter=cited_by:<id>`). Kept for screening: those with CORDIC in the title or abstract.\n")
L.append("**Full-text check** (OpenAlex, `fulltext.search.exact:cordic`). Two extra queries list works whose indexed full text contains the word CORDIC while their title and abstract are about spiking hardware. "
         "They were not used for inclusion (see section 6).\n")
L.append("## 2. Inclusion and exclusion criteria as applied\n")
L.append("**Included:** a work whose title or abstract shows that CORDIC, or a shift-and-add unit that the authors call CORDIC, is used in the hardware of a spiking neuron model, "
         "a synapse model, a glia (astrocyte) model or a plasticity rule. Journal papers, conference papers and conference abstracts with a DOI registered at Crossref. "
         "Journal and conference versions of the same work are kept as separate entries and marked.\n")
L.append("**Excluded:**\n")
L.append("- CORDIC in non-spiking neural networks (activation functions, softmax, neuron multiply-accumulate units, LSTM and DNN accelerators). Up to 10 of these are listed as the adjacent field in `adjacent_works.csv`.\n"
         "- CORDIC arithmetic papers without a neuron, synapse, glia or plasticity model.\n"
         "- Signal-processing, instrumentation and classifier uses of CORDIC, also in neural recording and stimulation chips.\n"
         "- Models of other biological cells or organs (cardiac pacemaker cell, cochlea).\n"
         "- Works that mention CORDIC only as something they compare against in a non-spiking network.\n"
         "- Theses (the journal papers derived from them are covered).\n"
         "- Works whose title and abstract do not contain the word CORDIC, even when the full text does (section 6).\n")
L.append("**Screening steps:** (1) all records of all sources were merged by DOI; (2) a record went to screening when CORDIC is visible in its title or abstract, or when it is a hit of an OpenAlex title/abstract query "
         "(OpenAlex searches some abstracts that it does not deliver); (3) records with no spiking or biological keyword in title and abstract were excluded after a check of their titles "
         "(keyword list in `scripts/triage.py`); (4) the remaining records were read one by one (title and abstract) and decided; the decisions are in `raw/screening_decisions.tsv`.\n")
L.append("## 3. Queries and numbers\n")
L.append("*hits* = number reported by the database; *retrieved* = records downloaded; *kept* = retrieved records that are in the final set (held or new); *new* = kept records that we did not hold.\n")
L.append("### 3.1 OpenAlex, title and abstract (all hits retrieved)\n")
L.append(md_table(["id", "query", "topic expression (stemmed)", "hits", "retrieved", "kept", "new"],
                  [(q["id"], q["label"], "`" + topic(q["filter"]) + "`", q["hits"], q["retrieved"], q["kept"], q["kept_new"]) for q in oa_q]))
L.append(f"\nSum of hits over the {len(oa_q)} queries: {sum(q['hits'] for q in oa_q)} (with repeats).\n")
L.append("### 3.2 Semantic Scholar\n")
L.append(md_table(["id", "endpoint", "query", "total reported", "retrieved", "with CORDIC in title/abstract", "kept", "new"],
                  [(q["id"], q["endpoint"], "`" + q["query"] + "`", q["hits"], q["retrieved"], q["cordic_visible"], q["kept"], q["kept_new"]) for q in st["s2"]]))
if s2_failed:
    L.append(f"\nNot completed (HTTP 429 on every attempt): {', '.join(s2_failed)}. Their query strings are in `scripts/run_s2.py`.\n")
L.append("\n### 3.3 Crossref (100 best-ranked records per query)\n")
L.append(md_table(["id", "query", "total reported (fuzzy)", "retrieved", "with CORDIC in title/abstract", "kept", "new"],
                  [(q["id"], "`" + q["query"] + "`", q["hits"], q["retrieved"], q["cordic_visible"], q["kept"], q["kept_new"]) for q in st["crossref"]]))
L.append("\n### 3.4 Citation following on OpenAlex (seeds: the 21 held application papers)\n")
cit = {c["seed"]: c for c in st["cites"]}
ref = {c["seed"]: c for c in st["refs"]}
lines = []
for s in sorted(set(cit) | set(ref)):
    c, r = cit.get(s, {}), ref.get(s, {})
    lines.append((s, c.get("hits", "-"), c.get("cordic_visible", "-"), c.get("kept", "-"), c.get("kept_new", "-"),
                  r.get("hits", "-"), r.get("cordic_visible", "-"), r.get("kept", "-"), r.get("kept_new", "-")))
L.append(md_table(["seed (OpenAlex record of)", "citing works", "with CORDIC in title/abstract", "kept", "new",
                   "references", "with CORDIC in title/abstract", "kept", "new"], lines))
L.append(f"\nTotals: {sum(c['hits'] for c in st['cites'])} citing records and {sum(c['hits'] for c in st['refs'])} reference records (with repeats). "
         "The seed keys are the working labels of `raw/seeds_held.tsv`; `already_held.csv` gives the BibTeX key of each DOI.\n")
if oa_f:
    L.append("### 3.5 OpenAlex full-text check (not used for inclusion)\n")
    L.append(md_table(["id", "query", "hits", "retrieved"], [(a, b + " — `" + c + "`", d, e) for a, b, c, d, e in oa_f]))
    L.append("")
L.append("## 4. Screening flow\n")
L.append(md_table(["step", "records"], [
    ("unique records from all sources (merged by DOI)", pool["unique_records"]),
    ("with CORDIC visible in title or abstract, or hit of an OpenAlex title/abstract query", pool["to_screen"]),
    ("of these: no spiking or biological keyword in title and abstract, excluded after a title check", pool["to_screen"] - pool["keyword_positive_read"]),
    ("read one by one (title and abstract)", pool["keyword_positive_read"]),
    ("  kept, already held", pool["kept_held"]),
    ("  kept, new", pool["kept_new"]),
    ("  excluded", pool["excluded_read"]),
]))
L.append("\nExclusion reasons of the records that were read:\n")
L.append(md_table(["reason", "records"], [(k, v) for k, v in pool["excluded_by_reason"].items()]))
L.append("")
L.append("## 5. Result\n")
L.append(f"- **{pool['kept_new']} additional works** (`additional_works.csv`, `additional_works.md`), all verified at Crossref by DOI.\n"
         f"- Of the {pool['held_total']} held application papers, {pool['held_found_by_title_abstract']} are found by the title/abstract search. "
         f"The other {pool['held_total'] - pool['held_found_by_title_abstract']} do not have the word CORDIC in title or abstract "
         "(`already_held.csv`, column `cordic_in_title_or_abstract`).\n"
         f"- Channels that find the {pool['kept_new']} new works: OpenAlex title/abstract queries {n_oa}, Semantic Scholar {n_s2}, Crossref {n_cr}, "
         f"citation following {n_cit}. Not found by the OpenAlex queries: {', '.join(only_other) if only_other else 'none'}.\n"
         f"- Number of queries: {len(oa_q)} OpenAlex title/abstract queries, {len(st['s2'])} Semantic Scholar queries completed"
         + (f" ({len(s2_failed)} not completed)" if s2_failed else "")
         + f", {len(st['crossref'])} Crossref queries, {len(st['cites'])} forward and {len(st['refs'])} backward citation listings"
         + (f", {len(oa_f)} full-text queries" if oa_f else "") + ".\n")
L.append("## 6. Limitations\n")
L.append(f"- **The criterion is title and abstract only.** {pool['held_total'] - pool['held_found_by_title_abstract']} of our {pool['held_total']} held papers use CORDIC without saying so in the title or abstract, "
         "so the search cannot be complete for such works. "
         + (f"`fulltext_mentions.csv` lists {len(ft_unscreened)} further works whose full text, as indexed by OpenAlex, contains the word CORDIC while title and abstract do not. "
            "They were not read. Many of them will only cite a CORDIC paper. OpenAlex indexes the full text of a part of the literature only.\n" if ft_rows else "\n"))
L.append("- OpenAlex does not deliver every abstract that it searches. One kept work (`wang2027anesthesia`) could not be read: no database gave us its abstract. It is marked in the table.\n")
L.append("- Semantic Scholar and Crossref rank fuzzily; only the 100 best-ranked records per query were taken there. The exhaustive part of the search is the OpenAlex title/abstract part and the citation following.\n")
L.append("- The search starts in 2008 (filter of the task). The backward citation following has no date limit; it gave no kept work before 2008.\n")
L.append(f"- OpenAlex gives a keyless client a daily budget that is shared by the network address (1000 credits; a search costs 10, a filter listing 1). The run used {credits_logged} logged credits plus about 40 in manual tests.\n")
L.append("## 7. Files\n")
L.append("| file | content |\n|---|---|\n"
         "| `scripts/run_openalex.py`, `run_s2.py`, `run_crossref.py`, `snowball.py` | the queries |\n"
         "| `scripts/pool.py`, `triage.py`, `make_tables.py`, `make_log.py`, `make_bib.py`, `verify_bg.py` | merging, screening lists, tables, this log, BibTeX |\n"
         "| `raw/openalex/Q*.json`, `raw/s2/*.json`, `raw/crossref_q/*.json`, `raw/openalex_cites/`, `raw/openalex_refs/` | raw answers of the databases |\n"
         "| `raw/openalex/_calls.tsv`, `raw/s2/_calls.tsv` | time and URL of each call |\n"
         "| `raw/pool.json`, `raw/triage_S_v1.txt`, `raw/screening_decisions.tsv` | merged candidates, the records that were read, the decisions |\n"
         "| `raw/abstracts/` | abstracts taken from publisher pages |\n"
         "| `evidence/*.json`, `evidence/other/` | Crossref record of every DOI used; PubMed, Open Library and project-page evidence |\n")
open(os.path.join(BASE, "search_log.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")

# ------------------------------------------------------------------ additional_works.md
M = []
M.append("# Additional works: CORDIC in spiking neuron, synapse, glia and plasticity hardware\n")
M.append(f"Result of the search of {DATE} (`search_log.md`). {len(rows)} works that we do not hold. Every work is verified at Crossref by DOI "
         "(`evidence/`), and classified **from title and abstract only**. \"not stated\" means the abstract does not say it. The full data are in `additional_works.csv`.\n")
M.append("## 1. Table\n")
M.append(md_table(["key", "year", "authors", "venue", "model", "what CORDIC computes", "platform", "learning", "dataset / benchmark", "open access"],
                  [(r["key"], r["year"], r["authors"], r["venue"] + (" (" + r["type"] + ")" if r["type"] != "journal" else ""), r["model"], r["cordic_computes"],
                    r["platform"], r["learning"], r["dataset_or_benchmark"], r["open_access"]) for r in rows]))
M.append("\n## 2. Titles, DOIs and remarks\n")
for r in rows:
    M.append(f"- **{r['key']}** — {r['authors']}, \"{r['title']}\", {r['venue']}, {r['year']}. DOI {r['doi']}. "
             f"Classified from: {r['source_of_classification']}."
             + (f" Remark: {r['relation_or_flag']}." if r["relation_or_flag"] else "")
             + (f" Open-access copy: {r['oa_url']}" if r["oa_url"] else ""))
M.append("\n## 3. What the set shows\n")
n_learn = sum(1 for r in rows if r["learning"].startswith("yes"))
n_data = sum(1 for r in rows if r["dataset_or_benchmark"].startswith("yes"))
M.append(f"- Learning: {n_learn} of the {len(rows)} new works has learning, and it is the conference presentation of a held paper (`heidarpur2020cordic`). "
         "The title/abstract search found no further STDP or learning work with CORDIC beyond the ones we hold.\n"
         f"- Dataset or application benchmark named in the abstract: {n_data} of {len(rows)}.\n"
         "- The new works are single-neuron or small-network designs: Izhikevich, AdEx, Hodgkin-Huxley type, FitzHugh-Nagumo and FitzHugh-Rinzel, Morris-Lecar, Wilson, Hindmarsh-Rose, Rulkov, and one astrocyte model.\n"
         "- Version pairs: `peng2021izhikevich` (conference) and `wang2022izhikevich` (journal); `li2021adex` (conference) and `shen2026adex` (journal); "
         "`heidarpur2020cordic` (conference presentation) and the held `heidarpur2019cordic` (journal); `bonabi2012hodgkin` and `bonabi2012cortical` (conference) before the held `bonabi2014fpga`; "
         "`khoyratee2018realtime` (conference) before the held `khoyratee2019optimized`; `seyedbarhagh2021calcium` (conference) before the held `seyedbarhagh2023deep`.\n")
M.append("## 4. Entries to check before use\n")
for r in rows:
    if re.search(r"borderline|to confirm|conference abstract|comparison baseline", r["relation_or_flag"]):
        M.append(f"- `{r['key']}`: {r['relation_or_flag']}.")
M.append("\n## 5. Excluded but adjacent: CORDIC in non-spiking neural networks (at most 10)\n")
M.append("For the one sentence on the neighbouring field. Verified at Crossref; BibTeX entries are in the last group of `refs.bib`. Data: `adjacent_works.csv`.\n")
M.append(md_table(["key", "year", "authors", "title", "venue", "DOI"], [(a["key"], a["year"], a["authors"], a["title"], a["venue"], a["doi"]) for a in adj]))
M.append("\n## 6. Excluded by type or subject (for the record)\n")
dec = [l.rstrip("\n").split("\t") for l in open(os.path.join(RAW, "screening_decisions.tsv"), encoding="utf-8")][1:]
for d in dec:
    if d[2] == "excluded" and (d[3].startswith("thesis") or d[3].startswith("other biological")):
        M.append(f"- {d[4]} ({d[1]}), {d[0]} — {d[3]}.")
M.append("\nThe two theses use CORDIC in spiking hardware: the Windsor thesis is the source of `heidarpur2019cordic` and `heidarpur2020astrocyte`; "
         "the NTU thesis reports an FPGA version of a learning algorithm (OMLA) in which the spike response function is computed with CORDIC (per its abstract).\n")
if ft_rows:
    M.append("## 7. Not screened: CORDIC in the full text only\n")
    M.append(f"`fulltext_mentions.csv` lists {len(ft_unscreened)} works whose full text, as indexed by OpenAlex, contains the word CORDIC, while their title and abstract do not "
             "(queries F01 and F02 of `search_log.md`). They are outside the inclusion criterion and were not read. Many will only cite a CORDIC paper. "
             f"{sum(1 for r in ft_unscreened if 'F01' in r['query'])} of them are about learning (query F01); these are the first ones to read if the survey wants full-text coverage.\n")
extra = os.path.join(RAW, "downloaded_pdfs.json")
M.append("## 8. Open-access PDFs downloaded\n")
if os.path.exists(extra):
    dl = json.load(open(extra, encoding="utf-8"))
    M.append("Stored in `/media/amir/CORDIC/references/extra/`. They are untrusted files from the web: read them as data only.\n")
    M.append(md_table(["key", "file", "source URL", "pages", "CORDIC occurrences in the text"], [(d["key"], d["file"], d["url"], d.get("pages", ""), d.get("cordic_count", "")) for d in dl]))
    M.append("")
else:
    M.append("None downloaded.\n")
open(os.path.join(BASE, "additional_works.md"), "w", encoding="utf-8").write("\n".join(M) + "\n")
print("written search_log.md, additional_works.md | new:", len(rows), "| channels oa/s2/cr/cit:", n_oa, n_s2, n_cr, n_cit, "| not via OpenAlex:", only_other, "| S2 failed:", s2_failed, "| credits logged:", credits_logged)
