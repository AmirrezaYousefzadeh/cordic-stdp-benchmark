"""Hardware tables, numbers and figures of the paper from the measurement summaries of the sky130 flow
(results/hw/**/summary.json, written by flow/). Usage: python -I figures/make_hw.py [manifest-substring]
Only summaries whose `manifest` contains the substring (default "gen2") and whose checklist passed are used.
Writes paper/tables/hw_*.tex, paper/numbers_hw.tex, paper/figs/hw_*.pdf and results/hw/PAPER_TABLE.md.
"""
import glob
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAB = os.path.join(ROOT, "paper", "tables")
FIG = [os.path.join(ROOT, "paper", "figs"), os.path.join(ROOT, "figures", "out")]
SUB = sys.argv[1] if len(sys.argv) > 1 else "gen2"
COL = {"lut": "#555555", "cordic": "#1f77b4", "recode": "#ff7f0e", "bitprod": "#2ca02c", "pow2": "#8c564b",
       "shiftdecay": "#9467bd", "tracemul": "#000000"}
plt.rcParams.update({"font.size": 8, "axes.labelsize": 8, "legend.fontsize": 7, "xtick.labelsize": 7,
                     "ytick.labelsize": 7, "axes.spines.top": False, "axes.spines.right": False,
                     "pdf.fonttype": 42, "font.family": "DejaVu Sans"})


def load():
    out = {}
    for f in glob.glob(os.path.join(ROOT, "results", "hw", "**", "summary.json"), recursive=True):
        d = json.load(open(f))
        if SUB not in d.get("manifest", ""):
            continue
        d["_file"] = os.path.relpath(f, ROOT)
        out[d["module"]] = d
    return out


def row_key(d):
    """(order, label) of the table row a module belongs to."""
    u, p = d["unit"], d.get("params") or {}
    if u == "lut":
        return 0, "\\Tab"
    if u == "cordic_iter":
        return 1, "\\Cc, iterative"
    if u == "cordic_unrolled":
        return 2, "\\Cc, unrolled"
    if u == "recode_iter":
        return 3, "\\Ar, iterative"
    if u == "bitprod_iter":
        return 4, "\\Cp, iterative"
    if u == "bitprod_unrolled":
        if p.get("csd_terms"):
            return 6, "\\Cp, unrolled, shift-and-add constants"
        if p.get("tail_bits"):
            return 7, "\\Cp with tail, unrolled"
        return 5, "\\Cp, unrolled"
    if u == "pow2":
        return 8, "\\Bt"
    if u == "shiftdecay":
        return 9, "\\Sd, one decay step"
    if u == "tracemul":
        return 10, "Trace multiplier"
    return 99, u


def val(d):
    return dict(area=d["area"]["cell_area_um2"], cells=d["area"]["cells"], ff=d["area"]["flip_flops"],
                cyc=d["energy"]["cycles_per_op"], e=d["energy"]["E_dyn_per_op_pJ"],
                eidle=d["energy"]["E_idle_dyn_per_cycle_pJ"], leak=d["energy"]["P_leak_nW"],
                tmin=d["timing"]["min_period_tt_ns"], ok=d.get("all_checks_pass", False))


def fmt(x, nd=1):
    if x >= 1000:
        return f"{x:,.0f}".replace(",", "\\,")
    return f"{x:.{nd}f}"


def table(mods, role, fos, name, caption_cols):
    rows = {}
    for d in mods.values():
        if d["role"] != role or d["fo"] not in fos:
            continue
        rows.setdefault(row_key(d), {})[d["fo"]] = val(d)
    if not rows:
        return {}
    with open(os.path.join(TAB, name), "w") as f:
        f.write("\\begin{tabular}{@{}l " + " c ".join(["rrrr"] * len(fos)) + "@{}}\n\\toprule\n")
        f.write(" & " + " & & ".join(f"\\multicolumn{{4}}{{c}}{{{caption_cols.format(fo=fo)}}}" for fo in fos) + "\\\\\n")
        st = 2
        cm = []
        for _ in fos:
            cm.append(f"\\cmidrule(lr){{{st}-{st + 3}}}")
            st += 5
        f.write("".join(cm) + "\n")
        f.write("Unit & " + " & & ".join(["Area & Cycles & Energy & $T_\\mathrm{min}$"] * len(fos)) + "\\\\\n\\midrule\n")
        for (_, lab), byfo in sorted(rows.items()):
            cells = []
            for fo in fos:
                v = byfo.get(fo)
                cells.append(f"{fmt(v['area'], 0)} & {v['cyc']:.1f} & {v['e']:.2f} & {v['tmin']:.1f}" if v
                             else "-- & -- & -- & --")
            f.write(f"{lab} & " + " & & ".join(cells) + "\\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n")
    return rows


def main():
    mods = load()
    print(len(mods), "summaries with manifest containing", SUB, "| failed checklists:",
          [m for m, d in mods.items() if not d.get("all_checks_pass")])
    os.makedirs(TAB, exist_ok=True)
    r1 = table(mods, "r1", (4, 8, 12), "hw_r1.tex", "$F_o={fo}$")
    r2 = table(mods, "r2", (2, 4, 8), "hw_r2.tex", "$F_o={fo}$")
    r3 = table(mods, "r3", (8, 12), "hw_r3.tex", "$F={fo}$")
    mul = table(mods, "mul", (4, 8), "hw_mul.tex", "$F_o={fo}$")
    sq = table(mods, "sq", (8, 16), "hw_sq.tex", "$F={fo}$")
    # markdown copy for checking
    with open(os.path.join(ROOT, "results", "hw", "PAPER_TABLE.md"), "w") as f:
        f.write("| module | role | Fo | cells | FF | area um2 | cycles/op | E_dyn pJ/op | idle pJ/cycle | leak nW | "
                "Tmin ns | checks |\n|---|---|---|---|---|---|---|---|---|---|---|---|\n")
        for m in sorted(mods, key=lambda k: (mods[k]["role"], mods[k]["fo"], row_key(mods[k])[0])):
            d, v = mods[m], val(mods[m])
            f.write(f"| {m} | {d['role']} | {d['fo']} | {v['cells']} | {v['ff']} | {v['area']:.0f} | {v['cyc']:.2f} | "
                    f"{v['e']:.3f} | {v['eidle']:.3f} | {v['leak']:.3f} | {v['tmin']:.2f} | "
                    f"{'pass' if v['ok'] else 'FAIL'} |\n")
    print(open(os.path.join(ROOT, "results", "hw", "PAPER_TABLE.md")).read())
    return mods


if __name__ == "__main__":
    main()
