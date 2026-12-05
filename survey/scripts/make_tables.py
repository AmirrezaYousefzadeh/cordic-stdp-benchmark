#!/usr/bin/env python3
"""Write the result tables of the literature search.   Run:  python3 -I scripts/make_tables.py

Outputs (all under survey/):
  additional_works.csv, additional_works.md   kept works that are not held
  adjacent_works.csv                          excluded-but-adjacent works (non-spiking, at most 10)
  already_held.csv                            the 21 held application papers against Crossref
  raw/additional_spec.json                    input of make_bib.py (additional + adjacent entries)
  raw/screening_decisions.tsv                 decision for every candidate that was read
  raw/query_stats.json                        numbers used by search_log.md
The classification of each kept work was made by reading its title and abstract only (see CLASS below).
"""
import csv
import glob
import html
import json
import os
import re
import sys

BASE = "/media/amir/CORDIC/survey"
RAW = os.path.join(BASE, "raw")
sys.path.insert(0, os.path.join(BASE, "scripts"))
import lit  # noqa: E402

A = "abstract"
# doi: (key, model, what CORDIC computes, platform, learning, dataset/benchmark, source of classification, relation/flag)
CLASS = {
 "10.3389/conf.neuro.11.2009.08.109": ("beuler2009dataflow", "Hodgkin-Huxley type (Huber-Braun) neuron", "all mathematical functions of the model and the divisions (32-bit floating point, pipelined)", "FPGA (family not stated)", "no", "no", A, "conference abstract (not a full paper)"),
 "10.1109/fpl.2009.5272558": ("zhang2009neuroprocessor", "biophysical (conductance-based, ion-channel kinetics) somatic neuron", "nonlinear functions that regulate spike generation (not named)", "FPGA (family not stated), 32-bit floating point", "no", "no", A, ""),
 "10.5220/0004152605220528": ("bonabi2012hodgkin", "Hodgkin-Huxley neuron", "arithmetic of the model (functions not named); LUTs only in a few modules", "Xilinx Spartan-3", "no", "no", A, "earlier conference paper of the group of bonabi2014fpga (held)"),
 "10.1007/978-3-642-34475-6_30": ("bonabi2012cortical", "Hodgkin-Huxley network (16 neurons)", "not stated (\"computational techniques, such as CORDIC\")", "Xilinx FPGA (family not stated)", "no", "no", "abstract (publisher page)", "earlier conference paper of the group of bonabi2014fpga (held)"),
 "10.1109/tcsi.2016.2598161": ("heidarpour2016cordic", "adaptive exponential integrate-and-fire (AdEx)", "not stated in the abstract", "FPGA (family not stated)", "no", "no", A, "also in the background list"),
 "10.5220/0006499102470254": ("beuler2017huber", "Huber-Braun (simplified Hodgkin-Huxley type)", "model functions instead of LUTs (not named), 32-bit floating point", "Xilinx Virtex-6", "no", "no", "abstract (Semantic Scholar)", ""),
 "10.1109/newcas.2018.8585485": ("elnabawy2018izhikevich", "Izhikevich", "square term (multiplication/square)", "not stated (power 0.26-0.4 mW reported)", "no", "no", A, ""),
 "10.5954/icarob.2018.os9-3": ("khoyratee2018realtime", "Hodgkin-Huxley cortical neurons (FS, RS, LTS), 150-neuron network", "exponential", "FPGA (family not stated)", "no", "no", A, "earlier conference paper of khoyratee2019optimized (held)"),
 "10.1109/tbcas.2019.2953631": ("heidarpur2020astrocyte", "astrocyte and glutamate release (tripartite synapse, glutamate-IP3-Ca2+)", "nonlinear terms of the models (not named)", "FPGA (family not stated)", "no", "no", "title + abstract (CORDIC only in the title)", ""),
 "10.1109/iscas45731.2020.9180463": ("heidarpur2020cordic", "Izhikevich neurons with STDP", "neuron model and STDP rule adapted to CORDIC (functions not named)", "FPGA (family not stated)", "yes (STDP, on-FPGA online)", "no", "abstract (Semantic Scholar)", "conference presentation (1 page) of heidarpur2019cordic (held); same title and abstract"),
 "10.1109/newcas50681.2021.9462786": ("peng2021izhikevich", "Izhikevich", "square (fast-convergence CORDIC, linear mode)", "FPGA (family not stated)", "no", "no", A, "conference version of wang2022izhikevich"),
 "10.1109/icta53157.2021.9661975": ("li2021adex", "adaptive exponential integrate-and-fire (AdEx)", "not stated in the abstract (area-efficient fast CORDIC)", "FPGA (family not stated)", "no", "no", A, "conference version (2 pages) of shen2026adex"),
 "10.1109/mwscas47672.2021.9531702": ("seyedbarhagh2021calcium", "intracellular Ca2+ oscillation with amyloid-beta (IP3 receptor, SERCA, ryanodine receptor)", "not stated (multiplierless design with CORDIC)", "not stated", "no", "no", A, "borderline: cell-level Ca2+ model, glia not named in the abstract; earlier conference paper of seyedbarhagh2023deep (held)"),
 "10.1109/tcsii.2022.3187623": ("leigh2022morris", "Morris-Lecar", "not stated (fixed-point CORDIC implementation)", "FPGA (family not stated)", "no", "no", A, ""),
 "10.1109/tbcas.2022.3191004": ("wang2022izhikevich", "Izhikevich", "square (fast-convergence CORDIC)", "FPGA (family not stated)", "no", "no", A, "also in the background list; journal version of peng2021izhikevich"),
 "10.1109/icecs202256217.2022.9970933": ("seyedbarhagh2022cadex", "conductance-based adaptive exponential integrate-and-fire (CAdEx)", "not stated", "FPGA (family not stated)", "no", "no", A, ""),
 "10.1109/csci58124.2022.00080": ("vakil2022hyperbolic", "none implemented (aimed at hyperbolic models of neuronal spiking)", "trigonometric and hyperbolic functions", "Verilog HDL, no platform stated", "no", "no", A, "borderline: work in progress, CORDIC unit only"),
 "10.1109/tvlsi.2023.3296057": ("leigh2023hodgkin", "Hodgkin-Huxley", "multiplication, division, exponential", "FPGA (family not stated)", "no", "no", A, ""),
 "10.1109/tetci.2023.3300176": ("haghiri2024fitzhugh", "FitzHugh-Nagumo", "the nonlinear term, with a CORDIC IP core (function not named)", "Xilinx Virtex-4", "no", "no", A, ""),
 "10.1109/tencon61640.2024.10902968": ("guo2024dualmode", "Hodgkin-Huxley and AdEx in one reconfigurable neuron", "shared unit of both models (function not named; reconfigurable fast-convergence CORDIC)", "FPGA (family not stated)", "no", "no (aim: neurological disease simulation)", A, ""),
 "10.1109/tcsi.2024.3503421": ("majidifar2025fitzhugh", "FitzHugh-Rinzel with electromagnetic flux coupling", "trigonometric functions that approximate the nonlinear terms", "Xilinx Virtex-5", "no", "no", A, ""),
 "10.1109/access.2024.3417613": ("ghanbarpour2024wilson", "Wilson and Morris-Lecar", "one trigonometric function that replaces the nonlinear terms", "FPGA (family not stated)", "no", "no", A, ""),
 "10.1109/mwscas53549.2025.11244595": ("leigh2025hindmarsh", "Hindmarsh-Rose", "not stated", "FPGA (family not stated)", "no", "no", "title + abstract (CORDIC only in the title; abstract from Semantic Scholar)", ""),
 "10.1371/journal.pone.0327595": ("nadiri2025fitzhugh", "FitzHugh-Nagumo", "multiplications (adder and shifter operations)", "not stated (\"digital hardware\")", "no", "no", A, ""),
 "10.1038/s41598-025-01876-5": ("andabili2025izhikevich", "Izhikevich", "multiplications (adder and shifter operations)", "Xilinx Spartan-6", "no", "no", A, ""),
 "10.1016/j.vlsi.2026.102921": ("wang2027anesthesia", "spiking network with AdEx neurons (from index terms; abstract not read)", "unknown", "unknown (index term: FPGA)", "unknown", "unknown (application: closed-loop anesthesia regulation)", "title + OpenAlex title/abstract index match only (no database delivers the abstract)", "to confirm: abstract not available to us; CORDIC, spiking neural network and adaptive exponential integrate-and-fire match in the OpenAlex title/abstract index"),
 "10.1109/tcsi.2026.3736430": ("shen2026adex", "adaptive exponential integrate-and-fire (AdEx)", "exponential (area-efficient fast-convergence CORDIC)", "FPGA (family not stated)", "no", "no", A, "journal version of li2021adex"),
 "10.1109/mpcon69668.2026.11509024": ("roy2026fitzhugh", "FitzHugh-Nagumo", "not stated (precision study of a multiplierless CORDIC design)", "FPGA (family not stated)", "no", "no", A, ""),
 "10.1109/access.2026.3662681": ("luyen2026izhikevich", "Izhikevich", "multiplication (CORDIC multipliers with approximate adders)", "ASIC (technology not stated)", "no", "no", A, ""),
 "10.1016/j.ijepes.2026.112106": ("chen2026izhikevich", "Izhikevich (synaptically coupled)", "trigonometric (the quadratic term is rewritten in trigonometric form)", "FPGA (family not stated)", "no", "no", A, ""),
 "10.1016/j.rineng.2026.111810": ("majidifar2026rulkov", "memristive Rulkov", "not stated; CORDIC is one of three baseline implementations (LUT, hybrid, CORDIC)", "FPGA (family not stated)", "no", "no", A, "CORDIC only as a comparison baseline of the proposed power-of-2 model"),
}
BIB_OVERRIDES = {
 "beuler2009dataflow": ({}, "verified: crossref; conference abstract"),
 "bonabi2012hodgkin": ({"author": "Bonabi, Safa Yaghini and Asgharian, Hassan and Bakhtiari, Reyhaneh and Safari, Saeed and Ahmadabadi, Majid Nili", "publisher": "SciTePress"},
                       "verified: crossref (title, proceedings, pages, year); authors from OpenAlex (the Crossref record lists none)"),
 "bonabi2012cortical": ({"_type": "incollection", "booktitle": "Neural Information Processing ({ICONIP} 2012)", "series": "Lecture Notes in Computer Science"}, "verified: crossref"),
 "khoyratee2018realtime": ({"_type": "inproceedings", "booktitle": "Proceedings of International Conference on Artificial Life and Robotics"}, "verified: crossref"),
 "beuler2017huber": ({"publisher": "SciTePress"}, "verified: crossref"),
 "heidarpur2020astrocyte": ({"title": "{CORDIC}-Astrocyte: Tripartite Glutamate-{IP3}-{Ca$^{2+}$} Interaction Dynamics on {FPGA}"}, "verified: crossref"),
 "heidarpur2020cordic": ({}, "verified: crossref; one-page conference presentation of the journal paper heidarpur2019cordic"),
 "seyedbarhagh2021calcium": ({"title": "Digital Realization of {Ca$^{2+}$} Oscillation With Impact of Amyloid-$\\beta$"}, "verified: crossref"),
 "nadiri2025fitzhugh": ({}, "verified: crossref (pages = article number)"),
 "andabili2025izhikevich": ({}, "verified: crossref (pages = article number)"),
 "wang2027anesthesia": ({}, "verified: crossref (pages = article number; issue dated January 2027, online in 2026)"),
 "chen2026izhikevich": ({}, "verified: crossref (pages = article number)"),
 "majidifar2026rulkov": ({}, "verified: crossref (pages = article number)"),
}
IN_BACKGROUND = {"heidarpour2016cordic", "wang2022izhikevich"}

# excluded-but-adjacent: non-spiking neural-network uses of CORDIC (at most 10)
ADJACENT = [
 ("10.1016/j.micpro.2015.05.012", "sigmoid"), ("10.1109/ojcas.2020.3042743", "recon"), ("10.1109/isvlsi49217.2020.00024", "configurable"),
 ("10.1109/iscas45731.2020.9180864", "sigmoid"), ("10.1109/vdat50263.2020.9190498", "softmax"), ("10.1145/3596220", "scalable"),
 ("10.1109/tc.2023.3268400", "lstm"), ("10.23919/date56975.2023.10136960", "serial"), ("10.1109/tai.2024.3474648", "rnn"),
 ("10.1080/00207217.2012.669892", "exponent"),
]

# decisions for the keyword-positive candidates of the first reading (index in raw/triage_S_v1.txt)
EXCL = {
 "non-spiking neural network (activation function, MAC, softmax, LSTM/DNN; includes one erratum and two works that only compare against CORDIC)":
     [1, 14, 18, 19, 29, 35, 38, 39, 43, 48, 49, 51, 59, 62, 68, 71],
 "signal processing, instrumentation or classifier use of CORDIC (neural recording/stimulation SoCs, FFT, sensors, SVM, radar, SLAM)":
     [4, 7, 8, 9, 10, 12, 15, 21, 22, 27, 31, 40, 70, 78, 80],
 "CORDIC arithmetic or software only": [0, 74],
 "other biological model, not a neuron, synapse or glia model (cardiac pacemaker cell, cochlea)": [55, 66],
 "thesis (the derived journal papers are covered)": [16, 32],
}
HELD_FILES = [  # key, pdf file, doi, how the DOI was obtained, what the PDF prints, flag
 ("wu2021fast", "Efficient_Design_of_Spiking_Neural_Network_With_STDP_Learning_Based_on_Fast_CORDIC.pdf", "10.1109/TCSI.2021.3061766", "PDF metadata", "vol. 68, no. 6, June 2021, p. 2522", ""),
 ("heidarpur2019cordic", "CORDIC-SNN_On-FPGA_STDP_Learning_With_Izhikevich_Neurons.pdf", "10.1109/TCSI.2019.2899356", "PDF metadata", "vol. 66, no. 7, July 2019, p. 2651", ""),
 ("sheng2024asynchronous", "An_Energy-Efficient_and_High-Accuracy_Spiking_Neural_Network_Utilizing_Asynchronous_CORDIC_for_On-FPGA_STDP_Learning.pdf", "10.1109/APCCAS62602.2024.10808853", "PDF metadata", "APCCAS 2024, 5 pages", ""),
 ("bahrami2024spatial", "s41598-024-54043-7.pdf (second copy: Digital design of a spatial-pow-STDP learning block ... .pdf)", "10.1038/s41598-024-54043-7", "PDF metadata", "Scientific Reports (2024) 14:3388", ""),
 ("wang2026adaptive", "An Adaptive Pipelined CORDIC Approach for Izhikevich Neurons and STDP Learning.pdf", "10.1002/cta.70230", "PDF metadata", "Int. J. Circuit Theory Appl., 2026; 54:4046-4064", "year: issue of July 2026 (PDF and Crossref print date), but Crossref 'issued' is 2025-12-01 (online); OpenAlex lists 2025. Cite as 2026."),
 ("wu2025hybrid", "An_Efficient_and_Flexible_Hybrid_Implementation_of_Pair_and_Triplet-Based_STDP_Learning.pdf", "10.1109/ISCAS56072.2025.11044057", "PDF metadata", "ISCAS 2025, 5 pages", ""),
 ("huo2026anpot", "36.4_ANP-OT_..._Diagnosis.pdf", "10.1109/ISSCC49663.2026.11409049", "PDF metadata", "ISSCC 2026, 3 pages", "the title in Crossref and in the PDF starts with the ISSCC paper number '36.4'"),
 ("zhang2020lowcost", "1-s2.0-S0925231219316479-main.pdf", "10.1016/j.neucom.2019.11.045", "PDF metadata", "Neurocomputing 382 (2020) 106-115", ""),
 ("udeji2022addition", "FPGA_Implementation_of_Addition-based_CORDIC-SNN_With_Izhikevich_Neurons.pdf", "10.1109/SOCC56010.2022.9908081", "PDF metadata", "SOCC 2022, 6 pages", ""),
 ("kumar2026relance", "ReLANCE_A_Resource-Efficient_Low-Latency_Cortical_Neural_Acceleration_Engine.pdf", "10.1109/TVLSI.2026.3680055", "PDF metadata", "vol. 34, no. 6, June 2026, p. 2025", ""),
 ("hao2021respiratory", "1-s2.0-S0925231220317148-main.pdf", "10.1016/j.neucom.2020.10.101", "Crossref title search (the PDF metadata has no DOI; the DOI printed on page 1 agrees)", "Neurocomputing 423 (2021) 373-388", "OpenAlex lists the year 2020 (online); the volume is of 2021"),
 ("seyedbarhagh2023deep", "Deep_Brain_Stimulation_on_Ca2_Signalling_and_Neuro-Glial_Network_A_Digital_Implementation.pdf", "10.1109/TMRB.2023.3290979", "PDF metadata", "vol. 5, no. 3, August 2023, p. 704", ""),
 ("yang2019retinal", "Digital_Implementation_of_the_Retinal_Spiking_Neural_Network_under_Light_Stimulation.pdf", "10.1109/NER.2019.8716932", "Crossref title search (no DOI in the PDF)", "9th Int. IEEE/EMBS Conf. on Neural Engineering (NER), March 20-23, 2019, 4 pages", ""),
 ("abdelhafez2024memristive", "Efficient_FPGA_Realization_of_the_Memristive_Wilson_Neuron_Model_in_the_Face_of_Electromagnetic_Interference.pdf", "10.1109/ACCESS.2024.3450194", "PDF metadata", "IEEE Access vol. 12, 2024, p. 119973", ""),
 ("chen2026rulkov", "Efficient_Multiplierless_FPGA_Architecture_for_Brain-Inspired_Rulkov_Neuron_Mapping.pdf", "10.1109/TCSII.2025.3648509", "PDF metadata", "vol. 73, no. 3, March 2026, p. 298", "the DOI contains 2025 (online 26 Dec 2025) but the issue is of March 2026; OpenAlex lists 2025. Cite as 2026."),
 ("bonabi2014fpga", "fnins-08-00379.pdf", "10.3389/fnins.2014.00379", "PDF first page", "Front. Neurosci., November 2014, Volume 8, Article 379", "Crossref has no article number (379 is in the PDF and in OpenAlex)"),
 ("khoyratee2019optimized", "fnins-13-00377.pdf", "10.3389/fnins.2019.00377", "PDF first page", "Front. Neurosci. 13:377 (24 April 2019)", ""),
 ("hao2019purkinje", "fnins-13-01078.pdf", "10.3389/fnins.2019.01078", "PDF first page", "Front. Neurosci. 13:1078 (15 October 2019)", ""),
 ("zakaleh2026hyperbolic", "Low-Power_Hyperbolic_CORDIC_Design_of_the_Fitzhugh-Nagumo_Neuron_for_Neuromorphic_Systems.pdf", "10.1109/LES.2026.3710888", "PDF first page", "IEEE Embedded Systems Letters, accepted author version (early access)", "early access: no volume, issue or pages in Crossref yet (page field '1-1'); the PDF metadata subject wrongly says 'IEEE Transactions on Magnetics'; update before submission"),
 ("haghiri2026excitability", "Real-Time_Monitoring_and_Detection_of_Neural_Excitability_on_a_Neuromorphic_Hardware_Prototype.pdf", "10.1109/TIM.2026.3664556", "PDF metadata", "IEEE Trans. Instrum. Meas., vol. 75, 2026, Art. no. 4003615", "MISMATCH: the PDF prints article number 4003615; Crossref lists pages 1-15 and no article number. refs.bib uses the article number."),
 ("nazari2024hindmarsh", "s41598-024-54525-8.pdf", "10.1038/s41598-024-54525-8", "PDF metadata", "Scientific Reports (2024) 14:3833", ""),
]


def first_et_al(m, override=None):
    au = m.get("author") or []
    if override:
        fams = [x.split(",")[0].strip() for x in override.split(" and ")]
    else:
        fams = [a.get("family", a.get("name", "?")) for a in au]
    if not fams:
        return "(no authors in Crossref)"
    return fams[0] + (" et al." if len(fams) > 2 else (" and " + fams[1] if len(fams) == 2 else "")) + f" ({len(fams)})"


def clean(s):
    s = html.unescape(html.unescape(s or ""))
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).strip()


def yr(m):
    for k in ("published-print", "published", "issued"):
        dp = (m.get(k) or {}).get("date-parts", [[None]])[0]
        if dp and dp[0]:
            return dp[0]
    return ""


def venue(m):
    c = [clean(x) for x in (m.get("container-title") or [])]
    return c[-1] if (m.get("type") == "book-chapter" and c) else (c[0] if c else "")


def main():
    pool = json.load(open(os.path.join(RAW, "pool.json"), encoding="utf-8"))
    held = {h[2].lower(): h[0] for h in HELD_FILES}
    # ---------------- screening decisions
    idx = {}
    for l in open(os.path.join(RAW, "triage_S_v1.txt"), encoding="utf-8"):
        mm = re.match(r"\[S(\d+)\] (\d+|None) \| (.*?) \| (.*?) \| (\S+) \| ", l)
        if mm:
            idx[int(mm.group(1))] = (mm.group(5), mm.group(3), mm.group(2))
    dec = {}
    for reason, ids in EXCL.items():
        for i in ids:
            dec[idx[i][0]] = ("excluded", reason)
    for doi in CLASS:
        dec[doi] = ("kept (new)", CLASS[doi][7])
    for doi in held:
        dec.setdefault(doi, ("kept (held)", ""))
    undecided = [(i, k) for i, (k, t, y) in idx.items() if k not in dec]
    with open(os.path.join(RAW, "screening_decisions.tsv"), "w", encoding="utf-8") as f:
        f.write("id_or_doi\tyear\tdecision\treason_or_note\ttitle\n")
        for i in sorted(idx):
            k, t, y = idx[i]
            d = dec.get(k, ("UNDECIDED", ""))
            f.write(f"{k}\t{y}\t{d[0]}\t{d[1]}\t{t}\n")
    # ---------------- additional works
    rows, spec = [], []
    for doi, c in CLASS.items():
        key, model, comp, plat, learn, data, src, flag = c
        m = json.load(open(lit.doi_file(doi), encoding="utf-8"))["message"]
        p = pool.get(doi, {})
        ov, note = BIB_OVERRIDES.get(key, ({}, "verified: crossref"))
        typ = {"journal-article": "journal", "proceedings-article": "conference", "book-chapter": "conference (book series)"}.get(m.get("type"), m.get("type"))
        if key in ("khoyratee2018realtime",):
            typ = "conference"
        if key == "beuler2009dataflow":
            typ = "conference abstract"
        pages = m.get("article-number") or (m.get("page") or "")
        oa = p.get("oa_status") or ""
        rows.append({
            "key": key, "authors": first_et_al(m, ov.get("author")), "title": clean(" ".join(m.get("title", [""]))),
            "venue": venue(m), "type": typ, "year": yr(m), "volume": m.get("volume") or "", "issue": m.get("issue") or "",
            "pages": "" if pages == "1-1" else pages, "doi": m.get("DOI"), "model": model, "cordic_computes": comp,
            "platform": plat, "learning": learn, "dataset_or_benchmark": data,
            "open_access": ("yes (" + oa + ")") if oa in ("gold", "hybrid", "green", "bronze", "diamond") else ("no" if oa else "unknown"),
            "oa_url": p.get("oa_url") or "", "source_of_classification": src, "relation_or_flag": flag,
            "found_by": ";".join(sorted(set(re.sub(r"^(OAcit|OAref)-.*", r"\1", s).replace("OA-", "") for s in p.get("sources", [])))),
            "verified": note,
        })
        if key not in IN_BACKGROUND:
            spec.append({"key": key, "doi": doi, "overrides": ov, "note": note})
    rows.sort(key=lambda r: (r["year"], r["key"]))
    cols = ["key", "authors", "title", "venue", "type", "year", "volume", "issue", "pages", "doi", "model", "cordic_computes",
            "platform", "learning", "dataset_or_benchmark", "open_access", "oa_url", "source_of_classification",
            "relation_or_flag", "found_by", "verified"]
    with open(os.path.join(BASE, "additional_works.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    # ---------------- adjacent works
    adj = []
    for doi, word in ADJACENT:
        o = lit.crossref_doi(doi)
        m = o.get("message")
        if not m:
            print("ADJACENT not in Crossref:", doi)
            continue
        fam = (m.get("author") or [{}])[0].get("family", "anon")
        key = re.sub(r"[^a-z]", "", fam.lower()) + str(yr(m)) + word
        p = pool.get(doi.lower(), {})
        adj.append({"key": key, "authors": first_et_al(m), "title": clean(" ".join(m.get("title", [""]))), "venue": venue(m),
                    "year": yr(m), "doi": m.get("DOI"), "why_excluded": "non-spiking neural network (activation function or neuron arithmetic with CORDIC)",
                    "verified": "verified: crossref"})
        spec.append({"key": key, "doi": doi, "overrides": {}, "note": "verified: crossref; adjacent field (non-spiking neural network), not part of the surveyed set", "group": "adjacent"})
    with open(os.path.join(BASE, "adjacent_works.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(adj[0].keys()))
        w.writeheader()
        w.writerows(adj)
    json.dump(spec, open(os.path.join(RAW, "additional_spec.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # ---------------- already held
    hrows = []
    for key, pdf, doi, how, printed, flag in HELD_FILES:
        m = json.load(open(lit.doi_file(doi), encoding="utf-8"))["message"]
        s = lit.cr_summary(m)
        p = pool.get(doi.lower(), {})
        qs = sorted(set(x.replace("OA-", "") for x in p.get("sources", []) if re.match(r"OA-Q\d\d", x)))
        hrows.append({"key": key, "pdf_file": pdf, "doi": m.get("DOI"), "doi_obtained_from": how, "crossref_type": m.get("type"),
                      "authors": "; ".join(s["authors"]), "title": clean(s["title"]), "container": clean(s["container"]),
                      "year_print": s["print"], "date_online_or_issued": s["online"] or s["issued"], "volume": s["volume"] or "",
                      "issue": s["issue"] or "", "pages": s["page"] or "", "article_number": s["article-number"] or "",
                      "printed_in_pdf": printed, "match": "OK" if not flag else "CHECK", "remark": flag,
                      "cordic_in_title_or_abstract": "yes" if (p.get("cordic_in_title") or p.get("cordic_in_abstract")) else "no",
                      "found_by_openalex_queries": ";".join(qs) if qs else "none (CORDIC is not in its title or abstract)"})
    with open(os.path.join(BASE, "already_held.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(hrows[0].keys()))
        w.writeheader()
        w.writerows(hrows)
    # ---------------- query statistics
    kept_new = set(CLASS)
    kept_all = kept_new | set(held)
    cre = re.compile(r"cordic|co-?ordinate[\s-]+rotation(al)?[\s-]+digital[\s-]+computer", re.I)

    def stat(dois_titles):
        ds = set(d for d, _ in dois_titles if d)
        vis = sum(1 for d, t in dois_titles if cre.search(t or ""))
        return {"cordic_visible": vis, "kept": len(ds & kept_all), "kept_new": len(ds & kept_new), "kept_new_list": sorted(ds & kept_new)}
    stats = {"openalex": [], "s2": [], "crossref": [], "cites": [], "refs": []}
    for path in sorted(glob.glob(os.path.join(RAW, "openalex", "Q*.json"))):
        o = json.load(open(path, encoding="utf-8"))
        dt = [((w.get("doi") or "").replace("https://doi.org/", "").lower(), "cordic") for w in o["results"]]
        st = stat(dt)
        st.update({"id": o["id"], "label": o["label"], "filter": o["filter"], "hits": o["count"], "retrieved": o["retrieved"]})
        stats["openalex"].append(st)
    for path in sorted(glob.glob(os.path.join(RAW, "s2", "S*.json"))):
        o = json.load(open(path, encoding="utf-8"))
        dt = [(((p.get("externalIds") or {}).get("DOI") or "").lower(), (p.get("title") or "") + " " + (p.get("abstract") or "")) for p in o["results"]]
        st = stat(dt)
        st.update({"id": o["id"], "endpoint": o["endpoint"], "query": o["query"], "hits": o["total"], "retrieved": o["retrieved"]})
        stats["s2"].append(st)
    for path in sorted(glob.glob(os.path.join(RAW, "crossref_q", "C*.json"))):
        o = json.load(open(path, encoding="utf-8"))
        dt = [((m.get("DOI") or "").lower(), " ".join(m.get("title", [""])) + " " + (m.get("abstract") or "")) for m in o["results"]]
        st = stat(dt)
        st.update({"id": o["id"], "query": o["query"], "hits": o["total"], "retrieved": o["retrieved"]})
        stats["crossref"].append(st)
    for sub, name in (("openalex_cites", "cites"), ("openalex_refs", "refs")):
        for path in sorted(glob.glob(os.path.join(RAW, sub, "*.json"))):
            o = json.load(open(path, encoding="utf-8"))
            dt = []
            for w in o["results"]:
                inv = w.get("abstract_inverted_index") or {}
                dt.append(((w.get("doi") or "").replace("https://doi.org/", "").lower(), (w.get("title") or "") + " " + " ".join(inv.keys())))
            st = stat(dt)
            st.update({"seed": o["seed"], "seed_id": o["seed_id"], "hits": o["count"], "retrieved": o["retrieved"]})
            stats[name].append(st)
    vis_or_q = [p for p in pool.values() if p["cordic_in_title"] or p["cordic_in_abstract"] or any(re.match(r"OA-Q\d\d", s) for s in p["sources"])]
    stats["pool"] = {"unique_records": len(pool), "to_screen": len(vis_or_q), "keyword_positive_read": len(idx),
                     "kept_held": sum(1 for k in idx.values() if k[0] in held), "kept_new": len(kept_new),
                     "excluded_read": sum(len(v) for v in EXCL.values()), "excluded_by_reason": {k: len(v) for k, v in EXCL.items()},
                     "held_total": len(held), "held_found_by_title_abstract": sum(1 for d in held if pool.get(d, {}).get("cordic_in_title") or pool.get(d, {}).get("cordic_in_abstract") or any(re.match(r"OA-Q\d\d", s) for s in pool.get(d, {}).get("sources", [])))}
    json.dump(stats, open(os.path.join(RAW, "query_stats.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({"rows": rows, "adjacent": adj, "held": hrows}, open(os.path.join(RAW, "tables.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("additional:", len(rows), "| adjacent:", len(adj), "| held:", len(hrows), "| undecided:", undecided)
    print("pool:", stats["pool"])
    print("held not found by title/abstract:", [held[d] for d in held if not (pool.get(d, {}).get("cordic_in_title") or pool.get(d, {}).get("cordic_in_abstract") or any(re.match(r"OA-Q\d\d", s) for s in pool.get(d, {}).get("sources", [])))])


if __name__ == "__main__":
    main()
