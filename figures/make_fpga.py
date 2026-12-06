"""FPGA resource table and numbers of the paper from results/fpga/fpga.json (written by fpga/collect_fpga.py).
Usage: python -I fpga/collect_fpga.py && python -I figures/make_fpga.py
Writes paper/tables/fpga.tex (LUTs and flip-flops of every exponential unit, logic only: no DSP block, no block
RAM), paper/tables/fpga_sq.tex (squaring units) and paper/numbers_fpga.tex (\\fp{key}).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_hw as H  # noqa: E402  (row order and labels of the hardware tables)

ROOT = H.ROOT
TAB = H.TAB
NUM = {}
GROUPS = [("r1", 4), ("r1", 8), ("r1", 12), ("r2", 4), ("r2", 8), ("r3", 8), ("r3", 12)]


def load():
    d = json.load(open(os.path.join(ROOT, "results", "fpga", "fpga.json")))
    rows, lab = {}, {}
    for name, r in d["units"].items():
        o, k, tex, plain = H.variant(dict(unit=r["unit"], params=r["params"]))
        rows.setdefault((r["role"], k), {})[r["fo"]] = (name, r)
        lab[k] = (o, tex, plain)
    return d, rows, lab


def cell(r, mode="logic"):
    """LUTs and flip-flops of a unit; only netlists that passed the functional check are shown."""
    v = r.get(mode)
    return (str(v["lut"]), str(v["ff"])) if v and v.get("verified") else ("--", "--")


def main():
    d, rows, lab = load()
    keys = sorted({k for (role, k) in rows if role in ("r1", "r2", "r3", "mul") and k not in H.HIDE},
                  key=lambda q: lab[q][0])
    with open(os.path.join(TAB, "fpga.tex"), "w") as f:
        f.write("\\begin{tabular}{@{}l " + " c ".join(["rr"] * len(GROUPS)) + "@{}}\n\\toprule\n")
        f.write(" & " + " & & ".join(
            "\\multicolumn{2}{c}{R%s, %s}" % (role[1], ("$F_o=%d$" if role != "r3" else "$F=%d$") % fo)
            for role, fo in GROUPS) + "\\\\\n")
        st, cm = 2, []
        for _ in GROUPS:
            cm.append(f"\\cmidrule(lr){{{st}-{st + 1}}}")
            st += 3
        f.write("".join(cm) + "\n")
        f.write("Unit & " + " & & ".join(["LUT & FF"] * len(GROUPS)) + "\\\\\n\\midrule\n")
        for k in keys:
            cs = []
            for role, fo in GROUPS:
                src = rows.get((role, k), {}) if k != "mul" else (rows.get(("mul", k), {}) if role == "r1" else {})
                e = src.get(fo)
                mark = ""
                if e is None and k == "tab":          # no table with an input register at this size: the table
                    e = rows.get((role, "tab_or"), {}).get(fo)       # with an output register only, marked
                    mark = "$^\\dagger$"
                cs.append(" & ".join(c + (mark if i == 0 else "") for i, c in enumerate(cell(e[1]))) if e
                          else "-- & --")
            f.write(f"{lab[k][1]} & " + " & & ".join(cs) + "\\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n")
    with open(os.path.join(TAB, "fpga_sq.tex"), "w") as f:
        f.write("\\begin{tabular}{@{}l rr c rr@{}}\n\\toprule\n & \\multicolumn{2}{c}{$F=8$} & & "
                "\\multicolumn{2}{c}{$F=16$}\\\\\n\\cmidrule(lr){2-3}\\cmidrule(lr){5-6}\n"
                "Unit & LUT & FF & & LUT & FF\\\\\n\\midrule\n")
        for k in sorted({k for (role, k) in rows if role == "sq"}, key=lambda q: lab[q][0]):
            cs = []
            for fo in (8, 16):
                e = rows[("sq", k)].get(fo)
                cs.append(" & ".join(cell(e[1])) if e else "-- & --")
            f.write(f"{lab[k][1]} & " + " & & ".join(cs) + "\\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n")
    # numbers for the text
    for name, r in d["units"].items():
        for mode in ("logic", "hard"):
            v = r.get(mode)
            if v and v.get("verified"):
                for q in ("lut", "ff", "dsp", "bram18", "carry"):
                    NUM[f"{name}.{mode}.{q}"] = str(v[q])

    def lut(role, k, fo):
        e = rows.get((role, k), {}).get(fo)
        return e[1]["logic"]["lut"] if e and e[1].get("logic", {}).get("verified") else None

    for role, fos in (("r1", (4, 8, 12)), ("r2", (4, 8)), ("r3", (8, 12))):
        for k in {kk for (rr, kk) in rows if rr == role}:
            vals = []
            for fo in fos:
                a, b = lut(role, k, fo), lut(role, "tab", fo)
                if a is not None and b and k not in ("tab", "tab_or"):
                    NUM[f"x.{role}.{k}.fo{fo}.lut_vs_tab"] = H.sig(a / b, 2)
                    vals.append(a / b)
            if vals and k not in ("tab", "tab_or"):
                NUM[f"x.{role}.{k}.lut_vs_tab.min"] = H.sig(min(vals), 2)
                NUM[f"x.{role}.{k}.lut_vs_tab.max"] = H.sig(max(vals), 2)
    # the table of role R3 with 15 input bits has an output register only (lut_r3_fo12)
    def lut_any(role, k, fo):
        return lut(role, k, fo) if lut(role, k, fo) is not None else (lut(role, "tab_or", fo) if k == "tab" else None)
    for role, fo in GROUPS:
        t = lut_any(role, "tab", fo)
        for k in {kk for (rr, kk) in rows if rr == role}:
            a = lut(role, k, fo)
            if t and a and k not in ("tab", "tab_or"):
                NUM[f"x.{role}.tab.fo{fo}.lut_vs_{k}"] = H.sig(t / a, 2)
        if t is not None:
            NUM[f"{role}.tab.fo{fo}.lut"] = str(t)
    for role, fo in GROUPS:                              # the smallest unit (LUTs) of each group, and its LUTs
        cand = [(lut_any(role, k, fo), k) for k in {kk for (rr, kk) in rows if rr == role}
                if k not in ("tab_or", "sd") and lut_any(role, k, fo) is not None]
        if cand:
            v, k = min(cand)
            NUM[f"{role}.fo{fo}.smallest"] = lab[k][1]
            NUM[f"{role}.fo{fo}.smallest.lut"] = str(v)
    NUM["part"] = (d.get("part") or "").split("csga")[0].upper()
    NUM["n_units"] = str(sum(1 for r in d["units"].values() if r.get("logic", {}).get("verified")))
    NUM["n_failed"] = str(sum(1 for r in d["units"].values() for m in ("logic", "hard")
                              if m in r and not r[m].get("verified")))
    with open(os.path.join(ROOT, "paper", "numbers_fpga.tex"), "w") as f:
        f.write("% generated by figures/make_fpga.py; do not edit. Use as \\fp{key}.\n")
        f.write("\\makeatletter\n\\providecommand{\\fp}[1]{\\@ifundefined{fp@#1}{\\textbf{??}\\@latex@warning{"
                "FPGA number #1 undefined}}{\\@nameuse{fp@#1}}}\n")
        for k in sorted(NUM):
            f.write(f"\\@namedef{{fp@{k}}}{{{NUM[k]}}}\n")
        f.write("\\makeatother\n")
    print(open(os.path.join(TAB, "fpga.tex")).read())
    print(open(os.path.join(TAB, "fpga_sq.tex")).read())


if __name__ == "__main__":
    main()
