#!/usr/bin/env python3
"""Verify the background references against Crossref.  Run: python3 -I scripts/verify_bg.py
For each reference: a candidate DOI (only a lookup key, never trusted) and the expected title words and first-author
family name.  The Crossref record of the DOI is accepted only if title and first author agree; otherwise Crossref is
searched by title/author and the matching record is taken.  Result: raw/background_verified.json, evidence/<doi>.json."""
import json, os, re, sys
sys.path.insert(0, "/media/amir/CORDIC/survey/scripts")
import lit
BASE = "/media/amir/CORDIC/survey"
def norm(s): return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()
# key, candidate doi, expected title fragment, first-author family, search text
REFS = [
 ("walther1971unified", "10.1145/1478786.1478840", "unified algorithm for elementary functions", "walther", "Walther A unified algorithm for elementary functions 1971"),
 ("meher2009cordic", "10.1109/TCSI.2009.2025803", "50 years of cordic", "meher", "Meher 50 Years of CORDIC: Algorithms, Architectures, and Applications"),
 ("hu1993angle", "10.1109/12.192217", "angle recoding method for cordic", "hu", "Hu Naganathan An angle recoding method for CORDIC algorithm implementation"),
 ("andraka1998survey", "10.1145/275107.275139", "survey of cordic algorithms for fpga", "andraka", "Andraka A survey of CORDIC algorithms for FPGA based computers"),
 ("muller2016elementary", "10.1007/978-1-4899-7983-4", "elementary functions", "muller", "Muller Elementary Functions Algorithms and Implementation"),
 ("chen1972automatic", "10.1147/rd.164.0380", "automatic computation of exponentials logarithms ratios and square roots", "chen", "Chen Automatic computation of exponentials, logarithms, ratios and square roots IBM Journal of Research and Development 1972"),
 ("diehl2015unsupervised", "10.3389/fncom.2015.00099", "unsupervised learning of digit recognition using spike timing dependent plasticity", "diehl", "Diehl Cook Unsupervised learning of digit recognition using spike-timing-dependent plasticity"),
 ("izhikevich2003simple", "10.1109/TNN.2003.820440", "simple model of spiking neurons", "izhikevich", "Izhikevich Simple model of spiking neurons"),
 ("hodgkin1952quantitative", "10.1113/jphysiol.1952.sp004764", "quantitative description of membrane current", "hodgkin", "Hodgkin Huxley A quantitative description of membrane current and its application to conduction and excitation in nerve"),
 ("brette2005adaptive", "10.1152/jn.00686.2005", "adaptive exponential integrate and fire model", "brette", "Brette Gerstner Adaptive exponential integrate-and-fire model as an effective description of neuronal activity"),
 ("fitzhugh1961impulses", "10.1016/S0006-3495(61)86902-6", "impulses and physiological states in theoretical models of nerve membrane", "fitzhugh", "FitzHugh Impulses and physiological states in theoretical models of nerve membrane"),
 ("hindmarsh1984model", "10.1098/rspb.1984.0024", "model of neuronal bursting using three coupled first order differential equations", "hindmarsh", "Hindmarsh Rose A model of neuronal bursting using three coupled first order differential equations"),
 ("morrison2008phenomenological", "10.1007/s00422-008-0233-1", "phenomenological models of synaptic plasticity based on spike timing", "morrison", "Morrison Diesmann Gerstner Phenomenological models of synaptic plasticity based on spike timing"),
 ("pfister2006triplets", "10.1523/JNEUROSCI.1425-06.2006", "triplets of spikes in a model of spike timing dependent plasticity", "pfister", "Pfister Gerstner Triplets of spikes in a model of spike timing-dependent plasticity"),
 ("bi1998synaptic", "10.1523/JNEUROSCI.18-24-10464.1998", "synaptic modifications in cultured hippocampal neurons", "bi", "Bi Poo Synaptic modifications in cultured hippocampal neurons dependence on spike timing synaptic strength and postsynaptic cell type"),
 ("querlioz2013immunity", "10.1109/TNANO.2013.2250995", "immunity to device variations in a spiking neural network with memristive nanodevices", "querlioz", "Querlioz Immunity to device variations in a spiking neural network with memristive nanodevices"),
 ("hazan2018bindsnet", "10.3389/fninf.2018.00089", "bindsnet", "hazan", "Hazan BindsNET A machine learning-oriented spiking neural networks library in Python"),
 ("lecun1998gradient", "10.1109/5.726791", "gradient based learning applied to document recognition", "lecun", "LeCun Gradient-based learning applied to document recognition"),
 ("davies2018loihi", "10.1109/MM.2018.112130359", "loihi a neuromorphic manycore processor with on chip learning", "davies", "Davies Loihi: A neuromorphic manycore processor with on-chip learning"),
 ("jin2010implementing", "10.1109/IJCNN.2010.5596372", "implementing spike timing dependent plasticity on spinnaker neuromorphic hardware", "jin", "Jin Rast Galluppi Davies Furber Implementing spike-timing-dependent plasticity on SpiNNaker neuromorphic hardware"),
 ("frenkel2019odin", "10.1109/TBCAS.2018.2880425", "64k synapse 256 neuron online learning digital spiking neuromorphic processor", "frenkel", "Frenkel A 0.086-mm2 12.7-pJ/SOP 64k-synapse 256-neuron online-learning digital spiking neuromorphic processor in 28-nm CMOS"),
 ("cassidy2011combinational", "10.1109/ISCAS.2011.5937668", "combinational digital logic approach to stdp", "cassidy", "Cassidy Andreou Georgiou A combinational digital logic approach to STDP"),
 ("heidarpour2016cordic", "10.1109/TCSI.2016.2598161", "cordic based digital hardware for adaptive exponential integrate and fire neuron", "heidarpour", "Heidarpour Ahmadi Rashidzadeh A CORDIC based digital hardware for adaptive exponential integrate and fire neuron"),
 ("wang2018pipelined", "", "cordic", "wang", "Wang Luo Zhou pipelined CORDIC angle recoding Microelectronics Journal 2018"),
 ("wang2022izhikevich", "10.1109/TBCAS.2022.3191004", "cordic based izhikevich neuron with error suppression and compensation", "wang", "Wang A High-Accuracy and Energy-Efficient CORDIC Based Izhikevich Neuron With Error Suppression and Compensation"),
 ("shalan2020openlane", "10.1145/3400302.3415735", "building openlane", "shalan", "Shalan Edwards Building OpenLANE: a 130nm OpenROAD-based tapeout-proven flow"),
 ("ajayi2019openroad", "10.1145/3316781.3326334", "toward an open source digital flow first learnings from the openroad project", "ajayi", "Ajayi Toward an open-source digital flow: first learnings from the OpenROAD project"),
]
out = {}
for key, doi, frag, fam, text in REFS:
    status, m = "FAIL", None
    if doi:
        o = lit.crossref_doi(doi)
        mm = o.get("message")
        if mm:
            t = norm(" ".join(mm.get("title", [""])))
            au = mm.get("author") or mm.get("editor") or []
            f0 = norm(au[0].get("family", au[0].get("name", ""))) if au else ""
            if norm(frag) in t and (fam in f0 or not f0):
                status, m = "OK-doi", mm
            else:
                status = "DOI-MISMATCH(%s | %s)" % (t[:50], f0)
    if m is None:
        o = lit.crossref_search(text, 8)
        for it in o.get("message", {}).get("items", []):
            t = norm(" ".join(it.get("title", [""])))
            au = it.get("author") or []
            f0 = norm(au[0].get("family", "")) if au else ""
            if norm(frag) in t and fam in f0:
                lit.crossref_doi(it["DOI"])      # save evidence
                status, m = status.replace("FAIL", "") + " OK-search", it
                break
    s = lit.cr_summary(m) if m else {}
    out[key] = {"status": status.strip(), "doi": s.get("doi"), "summary": s}
    print(f"{key:28s} {status.strip():12s} {s.get('doi','-')} | {s.get('print') or s.get('issued','')} | {(s.get('title') or '')[:60]} | {s.get('container','')[:40]} | {s.get('volume')}({s.get('issue')}):{s.get('page')}")
json.dump(out, open(os.path.join(BASE, "raw", "background_verified.json"), "w"), ensure_ascii=False, indent=1)
