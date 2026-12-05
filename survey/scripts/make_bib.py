#!/usr/bin/env python3
"""Write survey/refs.bib from the saved Crossref records (evidence/*.json).

Run:  python3 -I scripts/make_bib.py
Every field comes from the Crossref record of the DOI unless the spec below gives an override; each override
names its source in the note.  Additional works are read from raw/additional_spec.json when it exists.
"""
import html
import json
import os
import re
import sys

BASE = "/media/amir/CORDIC/survey"
sys.path.insert(0, os.path.join(BASE, "scripts"))
import lit  # noqa: E402

PROPER = {"izhikevich", "hodgkin", "huxley", "fitzhugh", "nagumo", "hindmarsh", "rose", "morris", "lecar",
          "wilson", "rulkov", "purkinje", "loihi", "python", "hopfield", "rinzel", "huber", "braun", "hebbian",
          "alzheimer", "euler", "verilog", "xilinx", "hugh"}
LATEX = {"ä": '{\\"a}', "ö": '{\\"o}', "ü": '{\\"u}', "ï": '{\\"i}', "ë": '{\\"e}', "é": "{\\'e}", "è": "{\\`e}",
         "á": "{\\'a}", "à": "{\\`a}", "í": "{\\'i}", "ó": "{\\'o}", "ú": "{\\'u}", "ñ": "{\\~n}", "ç": "{\\c{c}}",
         "ã": "{\\~a}", "õ": "{\\~o}", "ø": "{\\o}", "å": "{\\aa}", "ć": "{\\'c}", "č": "{\\v{c}}", "š": "{\\v{s}}",
         "ž": "{\\v{z}}", "ł": "{\\l}", "ń": "{\\'n}", "ę": "{\\k{e}}", "ı": "{\\i}", "ş": "{\\c{s}}", "ğ": "{\\u{g}}",
         "Ö": '{\\"O}', "Ü": '{\\"U}', "É": "{\\'E}", "Á": "{\\'A}", "Ç": "{\\c{C}}", "Š": "{\\v{S}}", "ô": "{\\^o}",
         "ê": "{\\^e}", "î": "{\\^i}", "â": "{\\^a}", "û": "{\\^u}", "ý": "{\\'y}", "ř": "{\\v{r}}", "ě": "{\\v{e}}",
         "ß": "{\\ss}", "æ": "{\\ae}", "İ": "{\\.I}", "ő": "{\\H{o}}", "ű": "{\\H{u}}", "ą": "{\\k{a}}", "ś": "{\\'s}",
         "ź": "{\\'z}", "ż": "{\\.z}", "ț": "{\\c{t}}", "ș": "{\\c{s}}", "ă": "{\\u{a}}",
         "–": "--", "—": "---", "‐": "-", "‑": "-", "’": "'", "‘": "`", "“": "``", "”": "''", "µ": "$\\mu$",
         "μ": "$\\mu$", "×": "$\\times$", "β": "$\\beta$", "²": "$^2$", " ": " ", " ": " ", "​": "",
         "‐": "-", "−": "-", "°": "$^\\circ$", "α": "$\\alpha$", "≤": "$\\le$", "ﬁ": "fi"}


def tex(s):
    out = []
    for ch in s:
        if ord(ch) < 128:
            out.append(ch)
        elif ch in LATEX:
            out.append(LATEX[ch])
        else:
            WARN.append("unmapped character %r in %r" % (ch, s[:60]))
            out.append(ch)
    s = "".join(out)
    s = s.replace("&", "\\&").replace("%", "\\%").replace("#", "\\#")
    return re.sub(r"(?<!\\)_", "\\_", s) if "$" not in s else s


def clean(s):
    s = html.unescape(html.unescape(s or ""))
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", s).strip()


def protect_part(p):
    core = re.sub(r"^[^A-Za-z0-9]+|[^A-Za-z0-9+]+$", "", p)
    if not core:
        return p
    acronym = bool(re.search(r"[A-Z]", core[1:]))          # capital after the first character
    proper = core.lower() in PROPER
    if (acronym or proper) and len(core) > 1:
        i = p.find(core)
        return p[:i] + "{" + core + "}" + p[i + len(core):]
    return p


def protect(title):
    words = []
    for w in title.split(" "):
        if "$" in w or "{" in w:
            words.append(w)
            continue
        parts = re.split(r"([-/])", w)
        words.append("".join(protect_part(p) if p not in "-/" else p for p in parts))
    return " ".join(words)


def names(m):
    out = []
    for a in m.get("author") or m.get("editor") or []:
        if "family" in a:
            fam, giv = a["family"].strip(), a.get("given", "").strip()
            out.append(tex(fam + (", " + giv if giv else "")))
        else:
            out.append("{" + tex(a.get("name", "?")) + "}")
    return " and ".join(out)


def year_of(m):
    for k in ("published-print", "published", "issued", "published-online"):
        dp = (m.get(k) or {}).get("date-parts", [[None]])[0]
        if dp and dp[0]:
            return str(dp[0])
    return ""


def entry(key, doi, ov=None, note="verified: crossref"):
    ov = dict(ov or {})
    rec = json.load(open(lit.doi_file(doi), encoding="utf-8"))
    m = rec["message"]
    typ = ov.pop("_type", {"journal-article": "article", "proceedings-article": "inproceedings",
                           "book": "book", "book-chapter": "incollection",
                           "posted-content": "misc"}.get(m.get("type"), "misc"))
    title = clean(" ".join(m.get("title", [""])))
    sub = clean(" ".join(m.get("subtitle", []) or []))
    if sub and sub.lower() not in title.lower():
        title = title + ": " + sub
    f = {}
    f["author"] = names(m)
    f["title"] = protect(tex(title))
    cont = clean((m.get("container-title") or [""])[0])
    if typ == "article":
        f["journal"] = tex(cont)
    elif typ in ("inproceedings", "incollection"):
        f["booktitle"] = tex(cont)
    if m.get("volume"):
        f["volume"] = m["volume"]
    if m.get("issue") and typ == "article":
        f["number"] = m["issue"]
    page = m.get("page")
    if page and page not in ("1-1",):
        f["pages"] = page.replace("-", "--")
    elif m.get("article-number"):
        f["pages"] = m["article-number"]
    if typ in ("book", "inproceedings", "incollection") and m.get("publisher"):
        f["publisher"] = tex(clean(m["publisher"]))
    f["year"] = year_of(m)
    f["doi"] = m.get("DOI", doi)
    for k, v in ov.items():
        if v is None:
            f.pop(k, None)
        else:
            f[k] = v
    f["note"] = note
    order = ["author", "title", "journal", "booktitle", "series", "edition", "volume", "number", "pages",
             "publisher", "address", "year", "doi", "howpublished", "url", "note"]
    lines = ["@%s{%s," % (typ, key)]
    for k in order + [k for k in f if k not in order]:
        if k in f and f[k] not in (None, ""):
            lines.append("  %-9s = {%s}," % (k, f[k]))
    lines.append("}")
    for need in ("author", "title", "year"):
        if not f.get(need):
            WARN.append(f"{key}: missing {need}")
    if typ == "article" and not f.get("pages"):
        WARN.append(f"{key}: no pages/article number in Crossref")
    return "\n".join(lines)


WARN = []
CR = "verified: crossref"

HELD = [  # the 21 held application papers
    ("wu2021fast", "10.1109/TCSI.2021.3061766", {}, CR),
    ("heidarpur2019cordic", "10.1109/TCSI.2019.2899356", {}, CR),
    ("sheng2024asynchronous", "10.1109/APCCAS62602.2024.10808853", {}, CR),
    ("bahrami2024spatial", "10.1038/s41598-024-54043-7", {}, CR + " (pages = article number)"),
    ("wang2026adaptive", "10.1002/cta.70230", {}, CR + " (issue of July 2026; first published online 1 Dec 2025)"),
    ("wu2025hybrid", "10.1109/ISCAS56072.2025.11044057", {}, CR),
    ("huo2026anpot", "10.1109/ISSCC49663.2026.11409049", {}, CR),
    ("zhang2020lowcost", "10.1016/j.neucom.2019.11.045", {}, CR),
    ("udeji2022addition", "10.1109/SOCC56010.2022.9908081", {}, CR),
    ("kumar2026relance", "10.1109/TVLSI.2026.3680055", {}, CR),
    ("hao2021respiratory", "10.1016/j.neucom.2020.10.101", {}, CR),
    ("seyedbarhagh2023deep", "10.1109/TMRB.2023.3290979",
     {"title": "Deep Brain Stimulation on {Ca$^{2+}$} Signalling and Neuro-Glial Network: A Digital Implementation"}, CR),
    ("yang2019retinal", "10.1109/NER.2019.8716932", {}, CR),
    ("abdelhafez2024memristive", "10.1109/ACCESS.2024.3450194", {}, CR),
    ("chen2026rulkov", "10.1109/TCSII.2025.3648509", {}, CR),
    ("bonabi2014fpga", "10.3389/fnins.2014.00379", {"pages": "379"},
     CR + "; article number 379 from the PDF and OpenAlex (Crossref has none)"),
    ("khoyratee2019optimized", "10.3389/fnins.2019.00377", {}, CR + " (pages = article number)"),
    ("hao2019purkinje", "10.3389/fnins.2019.01078", {}, CR + " (pages = article number)"),
    ("zakaleh2026hyperbolic", "10.1109/LES.2026.3710888", {}, CR + "; early access, no volume or pages yet"),
    ("haghiri2026excitability", "10.1109/TIM.2026.3664556", {"pages": "4003615"},
     CR + "; article number 4003615 from the PDF (Crossref lists pages 1-15 instead)"),
    ("nazari2024hindmarsh", "10.1038/s41598-024-54525-8", {}, CR + " (pages = article number)"),
]
CORDIC = [  # the 4 held CORDIC papers
    ("volder1959cordic", "10.1109/TEC.1959.5222693", {}, CR),
    ("garrido2016cordic", "10.1109/TCSII.2015.2483422", {}, CR),
    ("garrido2025uniformly", "10.1109/TCSI.2025.3560802", {}, CR),
    ("shukla2014hybrid", "10.1109/TC.2013.173", {}, CR),
]
BACKGROUND = [
    ("walther1971unified", "10.1145/1478786.1478840",
     {"booktitle": "Proceedings of the May 18--20, 1971, Spring Joint Computer Conference ({AFIPS} '71 Spring)",
      "pages": "379--385", "publisher": "ACM"},
     CR + "; end page from Semantic Scholar (Crossref gives only the first page)"),
    ("meher2009cordic", "10.1109/TCSI.2009.2025803", {}, CR),
    ("hu1993angle", "10.1109/12.192217", {}, CR),
    ("andraka1998survey", "10.1145/275107.275139",
     {"booktitle": "Proceedings of the 1998 {ACM/SIGDA} Sixth International Symposium on Field Programmable Gate Arrays ({FPGA} '98)",
      "publisher": "ACM"}, CR),
    ("muller2016elementary", "10.1007/978-1-4899-7983-4",
     {"title": "Elementary Functions: Algorithms and Implementation", "edition": "3", "address": "Boston, MA"},
     CR + "; subtitle and edition from the publisher page and Open Library"),
    ("chen1972automatic", "10.1147/rd.164.0380", {}, CR),
    ("diehl2015unsupervised", "10.3389/fncom.2015.00099", {"pages": "99"},
     CR + "; article number 99 from OpenAlex (Crossref has none)"),
    ("izhikevich2003simple", "10.1109/TNN.2003.820440", {}, CR),
    ("hodgkin1952quantitative", "10.1113/jphysiol.1952.sp004764", {}, CR),
    ("brette2005adaptive", "10.1152/jn.00686.2005", {}, CR),
    ("fitzhugh1961impulses", "10.1016/S0006-3495(61)86902-6", {}, CR),
    ("hindmarsh1984model", "10.1098/rspb.1984.0024", {}, CR),
    ("morrison2008phenomenological", "10.1007/s00422-008-0233-1", {}, CR),
    ("pfister2006triplets", "10.1523/JNEUROSCI.1425-06.2006", {}, CR),
    ("bi1998synaptic", "10.1523/JNEUROSCI.18-24-10464.1998", {}, CR),
    ("querlioz2013immunity", "10.1109/TNANO.2013.2250995", {}, CR),
    ("hazan2018bindsnet", "10.3389/fninf.2018.00089", {"pages": "89"},
     CR + "; article number 89 from OpenAlex (Crossref has none)"),
    ("lecun1998gradient", "10.1109/5.726791", {}, CR),
    ("davies2018loihi", "10.1109/MM.2018.112130359", {}, CR),
    ("jin2010implementing", "10.1109/IJCNN.2010.5596372", {}, CR),
    ("frenkel2019odin", "10.1109/TBCAS.2018.2880425",
     {"title": "A 0.086-mm$^2$ 12.7-{pJ/SOP} 64k-Synapse 256-Neuron Online-Learning Digital Spiking Neuromorphic Processor in 28-nm {CMOS}",
      "volume": "13", "number": "1", "pages": "145--158", "year": "2019"},
     "verified: crossref (title, authors, DOI) and PubMed 30418919 (year, volume, number, pages); the Crossref record still holds the early-access data"),
    ("cassidy2011combinational", "10.1109/ISCAS.2011.5937655", {}, CR),
    ("heidarpour2016cordic", "10.1109/TCSI.2016.2598161", {}, CR),
    ("wang2018cordic", "10.1016/j.mejo.2018.04.013", {}, CR),
    ("wang2022izhikevich", "10.1109/TBCAS.2022.3191004", {}, CR),
    ("shalan2020openlane", "10.1145/3400302.3415735",
     {"title": "Building {OpenLANE}: A 130nm {OpenROAD}-based Tapeout-Proven Flow",
      "booktitle": "Proceedings of the 39th International Conference on Computer-Aided Design ({ICCAD} '20)"}, CR),
    ("ajayi2019openroad", "10.1145/3316781.3326334",
     {"booktitle": "Proceedings of the 56th Annual Design Automation Conference ({DAC} '19)"}, CR),
]
MISC = r"""@misc{wolfyosys,
  author       = {Wolf, Claire},
  title        = {Yosys Open {SYnthesis} Suite},
  howpublished = {\url{https://yosyshq.net/yosys/}},
  note         = {verified: project page https://yosyshq.net/yosys/documentation.html, which asks for this form (fetched 2026-12-04)},
}

@misc{skywaterpdk,
  author       = {{Google} and {SkyWater Technology Foundry}},
  title        = {{SkyWater} Open Source {PDK}},
  howpublished = {\url{https://github.com/google/skywater-pdk}},
  note         = {verified: project README (fetched 2026-12-04); the project does not ask for a citation form; no year is stated there},
}"""


def main():
    out = ["% refs.bib -- survey of CORDIC in spiking-neural-network and neuromorphic hardware",
           "% Generated by survey/scripts/make_bib.py from the Crossref records in survey/evidence/ (2026-12-04).",
           "% Every entry was checked against a bibliographic database; the note field names the source.",
           "% For journals that use article numbers, the article number is in the pages field.",
           "% Remove the note fields before the final build if the style prints them.", ""]
    groups = [("Held application papers (21)", HELD), ("Held CORDIC papers (4)", CORDIC),
              ("Background references", BACKGROUND)]
    spec = os.path.join(BASE, "raw", "additional_spec.json")
    add, adj = [], []
    if os.path.exists(spec):
        for a in json.load(open(spec, encoding="utf-8")):
            (adj if a.get("group") == "adjacent" else add).append((a["key"], a["doi"], a.get("overrides", {}), a.get("note", CR)))
    if add:
        groups.append(("Additional works found by the search (heidarpour2016cordic and wang2022izhikevich are in the background group)", add))
    if adj:
        groups.append(("Adjacent field, excluded from the survey set: CORDIC in non-spiking neural networks", adj))
    keys = set()
    for name, grp in groups:
        out.append("% " + "=" * 70)
        out.append("% " + name)
        out.append("% " + "=" * 70)
        out.append("")
        for key, doi, ov, note in grp:
            if key in keys:
                WARN.append("duplicate key " + key)
            keys.add(key)
            out.append(entry(key, doi, ov, note))
            out.append("")
        if name.startswith("Background"):
            out.append(MISC)
            out.append("")
    open(os.path.join(BASE, "refs.bib"), "w", encoding="utf-8").write("\n".join(out))
    print("entries:", len(keys) + 2, "| warnings:", len(WARN))
    for w in WARN:
        print("  WARN", w)


if __name__ == "__main__":
    main()
