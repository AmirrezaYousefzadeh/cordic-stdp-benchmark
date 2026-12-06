"""Hardware tables, numbers and figures of the paper from the measurement summaries of the sky130 flow
(results/hw/<tag>/<module>/summary.json, written by flow/). Usage: python -I figures/make_hw.py [tag ...]
Default tags: v1 (the exponential units of rtl/gen2), v1r (the tables with an input register of rtl/gen2r: the
"Table" rows of the paper, with the same register boundary as the other single-cycle units), v1x (the 15-bit table of
rtl/gen2x, the same RTL file that rtl/gen2 marks probe_only) and m1 (the squaring units of rtl/gen_mult).
Only units whose checklist passed enter the tables; the others are listed on the terminal and in PAPER_TABLE.md.

Writes paper/tables/hw_{r1,r2,r3,sq,system}.tex, paper/numbers_hw.tex (every number that the text quotes, as
\\hw{key}), paper/figs/hw_*.pdf and results/hw/PAPER_TABLE.md, SYSTEM.md.

System-level estimate (hw_system.tex): arithmetic energy of the learning rule per training example,
  event-driven trace:  (pre_eval_live + post_read_live) x (E_unit + E_multiplier)
  clock-driven trace:  decay_nz x E_step (zero traces gated), and with the idle clock energy of the zero traces
  weight dependence:   w_eval x E_unit
with the event counts of the learning benchmark (results/e6_paper/paired.json: E_float and E_b2ceil_w8) and the
dynamic energy per operation of each unit. Leakage is added for the duration of one example.
"""
import glob
import json
import math
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAB = os.path.join(ROOT, "paper", "tables")
FIG = [os.path.join(ROOT, "paper", "figs"), os.path.join(ROOT, "figures", "out")]
TAGS = sys.argv[1:] or ["v1", "v1r", "v1x", "v1b", "m1"]
HIDE = {"tab_or"}                # rows kept out of the paper tables (they are in PAPER_TABLE.md)
DT_MS = 0.5                     # time step of the learning benchmark
N_IN = 784
COL = {"lut": "#555555", "cordic_iter": "#1f77b4", "cordic_unrolled": "#1f77b4", "recode_iter": "#ff7f0e",
       "bitprod_iter": "#2ca02c", "bitprod_unrolled": "#2ca02c", "pow2": "#8c564b", "shiftdecay": "#9467bd",
       "tracemul": "#000000"}
plt.rcParams.update({"font.size": 8, "axes.labelsize": 8, "legend.fontsize": 7, "xtick.labelsize": 7,
                     "ytick.labelsize": 7, "axes.spines.top": False, "axes.spines.right": False,
                     "pdf.fonttype": 42, "font.family": "DejaVu Sans"})
NUM = {}                        # key -> text, written to paper/numbers_hw.tex


def load():
    out, bad = {}, {}
    for f in glob.glob(os.path.join(ROOT, "results", "hw", "*", "*", "summary.json")):
        d = json.load(open(f))
        if d.get("tag") not in TAGS:
            continue
        d["_file"] = os.path.relpath(f, ROOT)
        (out if d.get("all_checks_pass") else bad)[d["module"]] = d
    return out, bad


def variant(d):
    """Row of a module inside its role's table: (order, key, LaTeX label, plain label)."""
    u, p = d["unit"], d.get("params") or {}
    if u == "lut":
        if p.get("inreg"):                       # input and output register, as every other single-cycle unit
            return 0, "tab", "\\Tab", "Table"
        return 0.5, "tab_or", "\\Tab, output register only", "Table, output register only"
    if u == "cordic_iter":
        return 1, "cc_it", "\\Cc, iterative", "Cordic, iterative"
    if u == "cordic_unrolled":
        return 2, "cc_un", "\\Cc, unrolled", "Cordic, unrolled"
    if u == "recode_iter":
        return 3, "ar_it", "\\Ar, iterative", "Recode, iterative"
    if u == "bitprod_iter":
        return 4, "cp_it", "\\Cp, iterative", "Const, iterative"
    if u == "bitprod_unrolled":
        if p.get("csd_terms"):
            return 6, "cp_un_sa", "\\Cp, shift-and-add constants", "Const, unrolled, shift-and-add"
        if p.get("tail_bits"):
            return 5, "cp_un", "\\Cp, unrolled", "Const, unrolled (with tail)"
        return 5, "cp_un", "\\Cp, unrolled", "Const, unrolled"
    if u == "pow2":
        return 8, "bt", "\\Bt", "Base2"
    if u == "shiftdecay":
        return 9, "sd", "\\Sd, one decay step", "Shift, one decay step"
    if u == "tracemul":
        return 10, "mul", "Trace multiplier", "Trace multiplier"
    if u == "cordic_sq_iter":
        n = p.get("n_frac")
        return 20 + n, f"sq_cc{n}", f"CORDIC square, $n={n}$", f"CORDIC square, n = {n}"
    if u == "seq_sq_iter":
        return 50, "sq_seq", "Sequential multiplier", "Sequential multiplier"
    if u == "comb_sq":
        return 51, "sq_comb", "Single-cycle multiplier", "Single-cycle multiplier"
    return 99, u, u, u


def val(d):
    e, a, t = d["energy"], d["area"], d["timing"]
    clk_uw = e.get("by_class_active_uW", {}).get("clock_buffers", {}).get("dynamic", 0.0)
    e_clk = clk_uw * 1e-6 * e["T_cycles"] * 100e-9 / e["M_operations"] * 1e12      # pJ per operation
    return dict(area=a["cell_area_um2"], cells=a["cells"], ff=a["flip_flops"], cyc=e["cycles_per_op"],
                e=e["E_dyn_per_op_pJ"], eidle=e["E_idle_dyn_per_cycle_pJ"], leak=e["P_leak_nW"],
                tmin=t["min_period_tt_ns"], util=d["hardening"]["utilisation_pct"],
                e_noclk=e["E_dyn_per_op_pJ"] - e_clk, e_above=e["E_dyn_per_op_above_idle_pJ"],
                area_logic=a.get("by_class", {}).get("logic", {}).get("area_um2"),
                area_synth=a.get("after_synthesis", {}).get("area_um2"))


def thin(t):
    """Thin spaces between groups of three digits, for numbers of five or more digits (IEEE style)."""
    return t.replace(",", "\\,") if len(t.replace(",", "").split(".")[0]) >= 5 else t.replace(",", "")


def fmt(x, nd=1):
    if x >= 1000:
        return thin(f"{x:,.0f}")
    return f"{x:.{nd}f}"


def sig(x, n=2):
    """x with n significant digits, as plain text (no exponent) for the paper."""
    if x == 0:
        return "0"
    d = n - 1 - int(math.floor(math.log10(abs(x))))
    r = round(x, d)
    if d <= 0:
        return thin(f"{r:,.0f}")
    return f"{r:.{d}f}"


def by_role(mods, role):
    """{variant key: {fo: (module name, values)}} and the row labels of a role."""
    rows, lab = {}, {}
    for m, d in mods.items():
        if d["role"] != role:
            continue
        o, k, tex, plain = variant(d)
        rows.setdefault(k, {})[d["fo"]] = (m, val(d))
        lab[k] = (o, tex, plain)
    return rows, lab


COLS = {"area": ("Area", "($\\mu$m$^2$)", lambda v: fmt(v["area"], 0)),
        "cyc": ("Cycles", "", lambda v: f"{v['cyc']:.1f}"),
        "e": ("Energy", "(pJ)", lambda v: sig(v["e"], 3)),
        "tmin": ("$T_\\mathrm{min}$", "(ns)", lambda v: f"{v['tmin']:.1f}")}


def table(mods, roles, fos, name, head, cols=("area", "cyc", "e", "tmin")):
    """One table with the chosen columns per precision; `roles` may add the multiplier rows."""
    rows, lab = {}, {}
    for r in roles:
        a, b = by_role(mods, r)
        rows.update(a)
        lab.update(b)
    nc = len(cols)
    with open(os.path.join(TAB, name), "w") as f:
        f.write("\\begin{tabular}{@{}l " + " c ".join(["r" * nc] * len(fos)) + "@{}}\n\\toprule\n")
        f.write(" & " + " & & ".join(f"\\multicolumn{{{nc}}}{{c}}{{{head.format(fo=fo)}}}" for fo in fos) + "\\\\\n")
        st, cm = 2, []
        for _ in fos:
            cm.append(f"\\cmidrule(lr){{{st}-{st + nc - 1}}}")
            st += nc + 1
        f.write("".join(cm) + "\n")
        f.write("Unit & " + " & & ".join([" & ".join(COLS[c][0] for c in cols)] * len(fos)) + "\\\\\n")
        f.write(" & " + " & & ".join([" & ".join(COLS[c][1] for c in cols)] * len(fos)) + "\\\\\n\\midrule\n")
        for k in sorted(rows, key=lambda q: lab[q][0]):
            if k in HIDE:
                continue
            cells = []
            for fo in fos:
                v = rows[k].get(fo)
                cells.append(" & ".join(COLS[c][2](v[1]) for c in cols) if v else " & ".join(["--"] * nc))
            f.write(f"{lab[k][1]} & " + " & & ".join(cells) + "\\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n")
    return rows, lab


def numbers_units(mods):
    for m, d in mods.items():
        v = val(d)
        NUM[f"{m}.area"] = fmt(v["area"], 0)
        NUM[f"{m}.cells"] = fmt(v["cells"], 0)
        NUM[f"{m}.ff"] = str(v["ff"])
        NUM[f"{m}.cyc"] = f"{v['cyc']:.1f}"
        NUM[f"{m}.e"] = sig(v["e"], 3)
        NUM[f"{m}.eidle"] = sig(v["eidle"], 2)
        NUM[f"{m}.leak"] = sig(v["leak"], 2)
        NUM[f"{m}.tmin"] = f"{v['tmin']:.1f}"


SD_WIDTH = {4: 9, 8: 13}        # fraction bits of the trace register of shiftdecay_r1_fo<fo>_k5g5 (W = fo + guard)


def events():
    pj = json.load(open(os.path.join(ROOT, "results", "e6_paper", "paired.json")))
    ev = pj["E_float"]["events_per_example"]
    out = dict(n_r1=ev["pre_eval_live"] + ev["post_read_live"], n_r2=ev["w_eval"], steps=ev["steps"],
               n_pre=ev["pre_eval"], n_post=ev["post_learn"], sd={})
    e6w6 = pj.get("E_b2ceil_w6", {}).get("events_per_example")
    if e6w6:
        out["sd6"] = dict(n_nz=e6w6["decay_nz"], steps=e6w6["steps"], w=6, source="results/e6_paper (E_b2ceil_w6)")
    f10 = os.path.join(ROOT, "results", "e10_shiftw", "paired.json")
    p10 = json.load(open(f10)) if os.path.exists(f10) else {}
    for fo, w in SD_WIDTH.items():
        c = p10.get(f"E_b2ceil_w{w}")
        if c:
            e = c["events_per_example"]
            out["sd"][fo] = dict(n_nz=e["decay_nz"], steps=e["steps"], w=w, acc_diff=c.get("diff_mean"),
                                 source="results/e10_shiftw (E_b2ceil_w%d)" % w)
    return out


def system(mods):
    """Arithmetic energy of the learning rule per training example, in nJ. Returns rows for the table."""
    ev = events()
    t_ex = ev["steps"] * DT_MS * 1e-3                     # seconds of one example
    r1, lab1 = by_role(mods, "r1")
    r2, lab2 = by_role(mods, "r2")
    mul, _ = by_role(mods, "mul")
    mulv = {fo: v for fo, (m, v) in mul.get("mul", {}).items()}
    out = {"r1": {}, "sd": {}, "r2": {}, "ev": ev, "t_ex": t_ex}
    for k, byfo in r1.items():
        if k in HIDE:
            continue
        for fo, (m, v) in byfo.items():
            if k == "sd":
                if fo not in ev["sd"]:
                    continue
                nz, st = ev["sd"][fo]["n_nz"], ev["sd"][fo]["steps"]
                dense = N_IN * st
                t_sh = st * DT_MS * 1e-3
                out["sd"][fo] = dict(module=m, gated=nz * v["e"] * 1e-3 + v["leak"] * t_sh,
                                     dense=(nz * v["e"] + (dense - nz) * v["eidle"]) * 1e-3 + v["leak"] * t_sh,
                                     e_step=v["e"], n_nz=nz, n_dense=dense, w=ev["sd"][fo]["w"])
            elif fo in mulv:
                e_eval = v["e"] + mulv[fo]["e"]
                out["r1"].setdefault(k, {})[fo] = dict(
                    module=m, e_eval=e_eval, dyn=ev["n_r1"] * e_eval * 1e-3,
                    leak=(v["leak"] + mulv[fo]["leak"]) * t_ex,
                    total=ev["n_r1"] * e_eval * 1e-3 + (v["leak"] + mulv[fo]["leak"]) * t_ex,
                    # the same unit when its clock is not gated: one idle cycle energy per clock cycle of the example
                    ungated=(v["eidle"] + mulv[fo]["eidle"]) * t_ex / 100e-9 * 1e-3)
    for k, byfo in r2.items():
        if k in HIDE:
            continue
        for fo, (m, v) in byfo.items():
            out["r2"].setdefault(k, {})[fo] = dict(module=m, dyn=ev["n_r2"] * v["e"] * 1e-3, leak=v["leak"] * t_ex,
                                                   total=ev["n_r2"] * v["e"] * 1e-3 + v["leak"] * t_ex)
    out["lab1"], out["lab2"] = lab1, lab2
    # robustness of the comparison event-driven (unit + multiplier) against clock-driven (Shift), Fo = 4:
    # three accountings of the dynamic energy x three sizings of the Shift register (fraction bits, count, unit)
    sdu = {}                                             # shift-decay units by register width W
    for m, d in mods.items():
        if d["unit"] == "shiftdecay" and d.get("all_checks_pass"):
            sdu[d["params"]["W"]] = (m, val(d))
    var = {}
    acc = {"total": "e", "noclk": "e_noclk", "above": "e_above"}
    sizings = [("w9_u9", ev["sd"].get(4), 9), ("w6_u10", ev.get("sd6"), 10), ("w9_u13", ev["sd"].get(4), 13)]
    for an, q in acc.items():
        for sn, cnt, wu in sizings:
            if cnt is None or wu not in sdu:
                continue
            sh = cnt["n_nz"] * sdu[wu][1][q] * 1e-3
            for k in ("tab", "cc_it", "cc_un", "ar_it", "cp_un"):
                v = r1.get(k, {}).get(4)
                if v and 4 in mulv:
                    evd = ev["n_r1"] * (v[1][q] + mulv[4][q]) * 1e-3
                    var[(an, sn, k)] = sh / evd
    out["var"] = var
    out["sdu"] = {w: (m, v["e"]) for w, (m, v) in sdu.items()}
    return out


def table_system(s):
    f1, f2 = (4, 8), (2, 4, 8)
    with open(os.path.join(TAB, "hw_system.tex"), "w") as f:
        f.write("\\begin{tabular}{@{}l rr@{}}\n\\toprule\n")
        f.write("\\emph{Trace, event-driven: unit and multiplier} & $F_o=4$ & $F_o=8$\\\\\n\\midrule\n")
        for k in sorted(s["r1"], key=lambda q: s["lab1"][q][0]):
            c = [sig(s["r1"][k][fo]["total"], 3) if fo in s["r1"][k] else "--" for fo in f1]
            f.write(f"{s['lab1'][k][1]} & " + " & ".join(c) + "\\\\\n")
        f.write("\\midrule\n\\emph{Trace, clock-driven} & 9-bit & 13-bit\\\\\n\\midrule\n")
        if s["sd"]:
            f.write("\\Sd{}, zero traces gated & " + " & ".join(
                sig(s["sd"][fo]["gated"], 3) if fo in s["sd"] else "--" for fo in f1) + "\\\\\n")
            f.write("\\Sd{}, every trace clocked & " + " & ".join(
                sig(s["sd"][fo]["dense"], 3) if fo in s["sd"] else "--" for fo in f1) + "\\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n\n\\vspace{4pt}\n\n")
        f.write("\\begin{tabular}{@{}l rrr@{}}\n\\toprule\n")
        f.write("\\emph{Weight dependence} & $F_o=2$ & $F_o=4$ & $F_o=8$\\\\\n\\midrule\n")
        for k in sorted(s["r2"], key=lambda q: s["lab2"][q][0]):
            c = [sig(s["r2"][k][fo]["total"], 3) if fo in s["r2"][k] else "--" for fo in f2]
            f.write(f"{s['lab2'][k][1]} & " + " & ".join(c) + "\\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n")
    with open(os.path.join(ROOT, "results", "hw", "SYSTEM.md"), "w") as f:
        ev = s["ev"]
        f.write("# Arithmetic energy of the learning rule per training example (estimate)\n\n"
                "Generated by `figures/make_hw.py`. Event counts per training example from "
                "`results/e6_paper/paired.json` (10 seeds, N = 100): "
                f"R1 evaluations with dt < 256 steps: {ev['n_r1']:.0f} (E_float); R2 evaluations: {ev['n_r2']:.0f}; "
                f"time steps: {ev['steps']:.0f} ({s['t_ex']:.3f} s); shift-decay steps on non-zero traces: "
                + "; ".join(f"{r['n_nz']:.0f} of {r['n_dense']:.0f} with a register of {r['w']} fraction bits "
                            f"({ev['sd'][fo]['source']})" for fo, r in sorted(s["sd"].items())) + ".\n\n"
                "Energy = count x dynamic energy per operation (unit, plus the trace multiplier for an event-driven "
                "trace) + leakage power x duration of the example. Storage (traces, time stamps, weights) and "
                "control are not included. `ungated` = idle clock energy of unit and multiplier if their clock ran "
                "for the whole example at 10 MHz.\n\n"
                "| trace unit (event-driven) | Fo | module | pJ per evaluation with multiplier | dynamic nJ | "
                "leakage nJ | total nJ | ungated clock nJ |\n|---|---|---|---|---|---|---|---|\n")
        for k in sorted(s["r1"], key=lambda q: s["lab1"][q][0]):
            for fo, r in sorted(s["r1"][k].items()):
                f.write(f"| {s['lab1'][k][2]} | {fo} | {r['module']} | {r['e_eval']:.3f} | {r['dyn']:.2f} | "
                        f"{r['leak']:.3f} | {r['total']:.2f} | {r['ungated']:.0f} |\n")
        f.write("\n| clock-driven trace | module | pJ per decay step | zero traces gated nJ | every trace clocked nJ |\n"
                "|---|---|---|---|---|\n")
        for fo, r in sorted(s["sd"].items()):
            f.write(f"| Shift | {r['module']} | {r['e_step']:.3f} | {r['gated']:.1f} | {r['dense']:.1f} |\n")
        f.write("\n| weight-dependence unit | Fo | module | dynamic nJ | leakage nJ | total nJ |\n|---|---|---|---|---|---|\n")
        for k in sorted(s["r2"], key=lambda q: s["lab2"][q][0]):
            for fo, r in sorted(s["r2"][k].items()):
                f.write(f"| {s['lab2'][k][2]} | {fo} | {r['module']} | {r['dyn']:.2f} | {r['leak']:.3f} | "
                        f"{r['total']:.2f} |\n")


def numbers_system(s):
    ev = s["ev"]
    NUM["sys.n_r1"] = thin(f"{ev['n_r1']:,.0f}")
    NUM["sys.n_r2"] = thin(f"{ev['n_r2']:,.0f}")
    for fo, r in s["sd"].items():
        NUM[f"sys.sd.fo{fo}.n_nz"] = thin(f"{r['n_nz']:,.0f}")
        NUM[f"sys.sd.fo{fo}.nzshare"] = sig(100 * r["n_nz"] / r["n_dense"], 2)
        NUM[f"sys.sd.fo{fo}.w"] = str(r["w"])
    NUM["sys.t_ex"] = f"{s['t_ex']:.2f}"
    NUM["sys.cycles_ex"] = sig(s["t_ex"] / 100e-9 / 1e6, 2)          # million clock cycles per example at 10 MHz
    for k, byfo in s["r1"].items():
        for fo, r in byfo.items():
            NUM[f"sys.r1.{k}.fo{fo}"] = sig(r["total"], 3)
            NUM[f"sys.r1.{k}.fo{fo}.eval"] = sig(r["e_eval"], 3)
            NUM[f"sys.r1.{k}.fo{fo}.ungated"] = sig(r["ungated"] * 1e-3, 2)   # microjoule
            NUM[f"sys.r1.{k}.fo{fo}.leakshare"] = sig(100 * r["leak"] / r["total"], 2)
    for fo, r in s["sd"].items():
        NUM[f"sys.sd.fo{fo}.gated"] = sig(r["gated"], 3)
        NUM[f"sys.sd.fo{fo}.dense"] = sig(r["dense"], 3)
    for k, byfo in s["r2"].items():
        for fo, r in byfo.items():
            NUM[f"sys.r2.{k}.fo{fo}"] = sig(r["total"], 3)


def numbers_variants(s):
    var = s.get("var", {})
    for k in ("tab", "cc_it", "cc_un", "ar_it", "cp_un"):
        vals = [v for (an, sn, kk), v in var.items() if kk == k]
        if vals:
            NUM[f"x.sys.var.{k}.min"] = sig(min(vals), 2)
            NUM[f"x.sys.var.{k}.max"] = sig(max(vals), 2)
        for an in ("total", "noclk", "above"):
            for sn in ("w9_u9", "w6_u10", "w9_u13"):
                if (an, sn, k) in var:
                    NUM[f"x.sys.var.{k}.{an}.{sn}"] = sig(var[(an, sn, k)], 2)
    for w, (m, e) in s.get("sdu", {}).items():
        NUM[f"sd.w{w}.e"] = sig(e, 3)
    if "sd6" in s["ev"]:
        NUM["sys.sd6.n_nz"] = thin(f"{s['ev']['sd6']['n_nz']:,.0f}")
    # memory accesses per example (reads and writes of traces and time stamps), for the text
    ev = s["ev"]
    NUM["sys.mem.event"] = thin(f"{2 * ev['n_pre'] + N_IN * ev['n_post']:,.0f}")
    if 4 in s["sd"]:
        NUM["sys.mem.clock"] = thin(f"{2 * s['sd'][4]['n_nz']:,.0f}")
        NUM["x.sys.mem.clock_vs_event"] = sig(2 * s["sd"][4]["n_nz"] / (2 * ev["n_pre"] + N_IN * ev["n_post"]), 2)


def numbers_spread():
    """Spread of area and energy over the layouts at 50 (or the accepted rung), 45 and 35 % utilization."""
    by = {}
    for f in glob.glob(os.path.join(ROOT, "results", "hw", "*", "*", "summary.json")):
        d = json.load(open(f))
        if d.get("tag") in ("v1", "v1r", "u45", "u35", "ru45", "ru35") and d.get("all_checks_pass"):
            by.setdefault(d["module"], []).append(val(d))
    da, de, n = [], [], 0
    for m, vs in by.items():
        if len(vs) < 2:
            continue
        n += 1
        a = [v["area"] for v in vs]
        e = [v["e"] for v in vs]
        da.append(100 * (max(a) - min(a)) / min(a))
        de.append(100 * (max(e) - min(e)) / min(e))
        NUM[f"spread.{m}.e.min"], NUM[f"spread.{m}.e.max"] = sig(min(e), 3), sig(max(e), 3)
        NUM[f"spread.{m}.area.min"], NUM[f"spread.{m}.area.max"] = fmt(min(a), 0), fmt(max(a), 0)
    if n:
        NUM["spread.n_units"] = str(n)
        NUM["spread.area.max_pct"] = sig(max(da), 2)
        NUM["spread.e.max_pct"] = sig(max(de), 2)


def ratio(name, a, b, n=2):
    """NUM[name] = a / b with n significant digits, if both exist."""
    if a is not None and b:
        NUM[name] = sig(a / b, n)


def g(rows, k, fo, q):
    v = rows.get(k, {}).get(fo)
    return v[1][q] if v else None


def numbers_ratios(mods, s):
    r1, _ = by_role(mods, "r1")
    r2, _ = by_role(mods, "r2")
    r3, _ = by_role(mods, "r3")
    sq, _ = by_role(mods, "sq")
    for role, rows, fos in (("r1", r1, (4, 8, 12)), ("r2", r2, (2, 4, 8)), ("r3", r3, (8, 12))):
        for fo in fos:
            for k in rows:
                if k == "tab":
                    continue
                for q in ("e", "area"):
                    ratio(f"x.{role}.{k}.fo{fo}.{q}_vs_tab", g(rows, k, fo, q), g(rows, "tab", fo, q))
            for q in ("e", "area"):                      # unrolled against iterative, of the same algorithm
                ratio(f"x.{role}.cc_it.fo{fo}.{q}_vs_un", g(rows, "cc_it", fo, q), g(rows, "cc_un", fo, q))
                ratio(f"x.{role}.cp_it.fo{fo}.{q}_vs_un", g(rows, "cp_it", fo, q), g(rows, "cp_un", fo, q))
                ratio(f"x.{role}.ar_it.fo{fo}.{q}_vs_cc_it", g(rows, "ar_it", fo, q), g(rows, "cc_it", fo, q))
                ratio(f"x.{role}.cp_un_sa.fo{fo}.{q}_vs_cp_un", g(rows, "cp_un_sa", fo, q), g(rows, "cp_un", fo, q))
    for role, rows, fos in (("r1", r1, (4, 8, 12)), ("r2", r2, (4, 8)), ("r3", r3, (8, 12))):
        for k in rows:                                   # range of a ratio over the precisions of a role
            for q in ("e", "area"):
                for ref in ("tab", "cc_it", "cc_un", "cp_un"):
                    vals = [g(rows, k, fo, q) / g(rows, ref, fo, q) for fo in fos
                            if g(rows, k, fo, q) is not None and g(rows, ref, fo, q)]
                    if vals and k != ref:
                        NUM[f"x.{role}.{k}.{q}_vs_{ref}.min"] = sig(min(vals), 2)
                        NUM[f"x.{role}.{k}.{q}_vs_{ref}.max"] = sig(max(vals), 2)
            cs = [100 * v["eidle"] * v["cyc"] / v["e"] for fo, (m, v) in rows[k].items()]
            NUM[f"x.{role}.{k}.clockshare.min"] = sig(min(cs), 2)
            NUM[f"x.{role}.{k}.clockshare.max"] = sig(max(cs), 2)
    mul, _ = by_role(mods, "mul")
    for fo in (4, 8):                                    # shares and totals of the system estimate
        t, m = s["r1"].get("tab", {}).get(fo), g(mul, "mul", fo, "e")
        if t and m:
            NUM[f"x.sys.mulshare.tab.fo{fo}"] = sig(100 * m / t["e_eval"], 2)
            NUM[f"x.sys.ungated_vs_active.tab.fo{fo}"] = sig(t["ungated"] / t["total"], 2)
        for k in s["r1"]:
            if fo in s["r1"][k]:
                cyc = g(r1, k, fo, "cyc")
                NUM[f"x.sys.duty.{k}.fo{fo}"] = sig(100 * s["ev"]["n_r1"] * cyc / (s["t_ex"] / 100e-9), 2)
        if fo in s["sd"] and t:
            ratio(f"x.sys.sd_dense_vs.tab.fo{fo}", s["sd"][fo]["dense"], t["total"])

    def tot(a, fa, b, fb):
        x, y = s["r1"].get(a, {}).get(fa), s["r2"].get(b, {}).get(fb)
        return x["total"] + y["total"] if x and y else None
    cfgs = {"tab4_tab2": tot("tab", 4, "tab", 2), "cc4_cc4": tot("cc_it", 4, "cc_it", 4),
            "cc8_cc8": tot("cc_it", 8, "cc_it", 8), "ar4_ar4": tot("ar_it", 4, "ar_it", 4),
            "ar8_ar8": tot("ar_it", 8, "ar_it", 8), "tab8_tab8": tot("tab", 8, "tab", 8)}
    for k, v in cfgs.items():
        if v:
            NUM[f"sys.cfg.{k}"] = sig(v, 3)                                       # nJ
            if cfgs["tab4_tab2"] and k != "tab4_tab2":
                NUM[f"x.sys.cfg.{k}_vs_tab4_tab2"] = sig(v / cfgs["tab4_tab2"], 2)
    for fo in (4, 8):
        a, b = s["r2"].get("cc_it", {}).get(fo), s["r2"].get("tab", {}).get(2)
        if a and b:
            NUM[f"x.sys.r2.cc_it.fo{fo}_vs_tab.fo2"] = sig(a["total"] / b["total"], 2)
        a = s["r2"].get("ar_it", {}).get(fo)
        if a and b:
            NUM[f"x.sys.r2.ar_it.fo{fo}_vs_tab.fo2"] = sig(a["total"] / b["total"], 2)
    for fo in (4, 8):                                    # event-driven evaluation against the clock-driven trace
        for k in s["r1"]:
            if fo in s["r1"][k] and fo in s["sd"]:
                ratio(f"x.sys.sd_vs.{k}.fo{fo}", s["sd"][fo]["gated"], s["r1"][k][fo]["total"])
                ratio(f"x.sys.{k}_vs_tab.fo{fo}", s["r1"][k][fo]["total"],
                      s["r1"].get("tab", {}).get(fo, {}).get("total"))
    for f_ in (8, 16):                                   # every pair of squaring units: x.sq.<a>.f<F>.<q>_vs_<b>
        for k in sq:
            for k2 in sq:
                if k != k2:
                    for q in ("e", "area"):
                        ratio(f"x.sq.{k}.f{f_}.{q}_vs_{k2}", g(sq, k, f_, q), g(sq, k2, f_, q))
    for m in ("lut_r1_fo4_ir", "bitprod_unrolled_r1_fo4_g0", "lut_r2_fo4_ir", "bitprod_unrolled_r2_fo4_g0",
              "lut_r3_fo8_ir", "bitprod_unrolled_r3_fo8_g1_tail4"):
        if m in mods:
            v = val(mods[m])
            NUM[f"{m}.area_logic"] = fmt(v["area_logic"], 0)
            NUM[f"{m}.logic_pct"] = sig(100 * v["area_logic"] / v["area"], 2)
            NUM[f"{m}.e_above"] = sig(v["e_above"], 3)
    # units that did not finish routing: their post-synthesis area (results/hw/extra/<module>_synthesis.json)
    for fx in glob.glob(os.path.join(ROOT, "results", "hw", "extra", "*_synthesis.json")):
        sx = json.load(open(fx))
        NUM[f"{sx['module']}.synth_area"] = fmt(sx["area_um2"], 0)
        NUM[f"{sx['module']}.synth_cells"] = fmt(sx["cells"], 0)
    fb = os.path.join(ROOT, "results", "hw", "extra", "pow2_r3_fo12_f11g0_synthesis.json")
    if os.path.exists(fb) and g(r3, "cc_it", 12, "area_synth"):
        sb = json.load(open(fb))
        ratio("x.r3.bt_synth_vs_cc_it.fo12.synth", sb["area_um2"], g(r3, "cc_it", 12, "area_synth"))
        fl = os.path.join(ROOT, "results", "hw", "extra", "lut_r3_fo12_synthesis.json")
        if os.path.exists(fl):
            ratio("x.r3.tab_synth_vs_bt_synth.fo12", json.load(open(fl))["area_um2"], sb["area_um2"])
    # the 15-bit table: post-synthesis area as a lower bound while (or if) it has no routed result
    fs = os.path.join(ROOT, "results", "hw", "extra", "lut_r3_fo12_synthesis.json")
    if os.path.exists(fs):
        sy = json.load(open(fs))
        NUM["lut_r3_fo12.synth_area"] = fmt(sy["area_um2"], 0)
        NUM["lut_r3_fo12.synth_cells"] = fmt(sy["cells"], 0)
        for k in r3:
            ratio(f"x.r3.tab_synth_vs_{k}.fo12", sy["area_um2"], g(r3, k, 12, "area"))
            ratio(f"x.r3.tab_synth_vs_{k}.fo12.synth", sy["area_um2"], g(r3, k, 12, "area_synth"))
            if g(r3, k, 12, "area_synth"):
                NUM[f"r3.{k}.fo12.area_synth"] = fmt(g(r3, k, 12, "area_synth"), 0)
    for q in ("area", "e"):                              # 15 input bits: unrolled Const against the iterative Cordic
        ratio(f"x.r3.cp_un.fo12.{q}_vs_cc_it", g(r3, "cp_un", 12, q), g(r3, "cc_it", 12, q))
        ratio(f"x.r3.cc_it.fo12.{q}_vs_cp_un", g(r3, "cc_it", 12, q), g(r3, "cp_un", 12, q))
    for q in ("area", "e"):                              # table against the better of the two conventional CORDICs
        vals = []
        for fo in (4, 8, 12):
            c = [x for x in (g(r1, "cc_it", fo, q), g(r1, "cc_un", fo, q)) if x is not None]
            t = g(r1, "tab", fo, q)
            if c and t:
                vals.append(min(c) / t)
        if vals:
            NUM[f"x.r1.ccbest.{q}_vs_tab.min"] = sig(min(vals), 2)
            NUM[f"x.r1.ccbest.{q}_vs_tab.max"] = sig(max(vals), 2)
    for q in ("area", "e"):                              # Recode against the iterative Cordic at 4 bits, in per cent
        a, b = g(r1, "ar_it", 4, q), g(r1, "cc_it", 4, q)
        if a and b:
            NUM[f"x.r1.ar_it.fo4.{q}_below_cc_it_pct"] = sig(100 * (1 - a / b), 2)
    for role, rows, fo in (("r1", r1, 4), ("r2", r2, 4), ("r3", r3, 8)):
        for q in ("area", "e"):                          # how far the unrolled Const is below the table, in per cent
            a, b = g(rows, "cp_un", fo, q), g(rows, "tab", fo, q)
            if a and b:
                NUM[f"x.{role}.cp_un.fo{fo}.{q}_below_tab_pct"] = sig(100 * (1 - a / b), 2)
    # ranges over the CORDIC squares (all n, both word lengths) against the two exact multipliers
    rr = {"cc_vs_comb.e": [], "comb_vs_cc.area": [], "cc_vs_seq.area": [], "cc_vs_seq.e": []}
    for k in sq:
        if not k.startswith("sq_cc"):
            continue
        for f_ in (8, 16):
            if g(sq, k, f_, "e") is None:
                continue
            if g(sq, "sq_comb", f_, "e"):
                rr["cc_vs_comb.e"].append(g(sq, k, f_, "e") / g(sq, "sq_comb", f_, "e"))
                rr["comb_vs_cc.area"].append(g(sq, "sq_comb", f_, "area") / g(sq, k, f_, "area"))
            if g(sq, "sq_seq", f_, "e"):
                rr["cc_vs_seq.area"].append(g(sq, k, f_, "area") / g(sq, "sq_seq", f_, "area"))
                rr["cc_vs_seq.e"].append(g(sq, k, f_, "e") / g(sq, "sq_seq", f_, "e"))
    for k, v in rr.items():
        if v:
            NUM[f"x.sq.{k}.min"], NUM[f"x.sq.{k}.max"] = sig(min(v), 2), sig(max(v), 2)
    # sensitivity run m1s: the squaring units at F = 8 with the same operands in random order (flow/stim.py SQ_SHUFFLE)
    shuf = {}
    for f in glob.glob(os.path.join(ROOT, "results", "hw", "m1s", "*", "summary.json")):
        d = json.load(open(f))
        if d.get("all_checks_pass"):
            shuf[d["module"]] = d["energy"]["E_dyn_per_op_pJ"]
    if "comb_sq_f8" in shuf and "comb_sq_f8" in mods:
        NUM["x.sq.comb.f8.shuffle_pct"] = sig(100 * (shuf["comb_sq_f8"] / val(mods["comb_sq_f8"])["e"] - 1), 2)
        for m in ("cordic_sq_iter_f8_n6", "cordic_sq_iter_f8_n8"):
            if m in shuf:
                NUM[f"x.sq.{m}.e_vs_comb_shuffled"] = sig(shuf[m] / shuf["comb_sq_f8"], 2)
        others = [abs(shuf[m] / val(mods[m])["e"] - 1) for m in shuf if m != "comb_sq_f8" and m in mods]
        if others:
            NUM["x.sq.iter.shuffle_pct.max"] = sig(100 * max(others), 1)
    NUM["x.max_leak"] = str(int(math.ceil(max(val(d)["leak"] for d in mods.values()))))
    shares = [100 * r["leak"] / r["total"] for byfo in list(s["r1"].values()) + list(s["r2"].values())
              for r in byfo.values()]
    NUM["x.sys.leakshare.max"] = str(int(math.ceil(max(shares)))) if shares else "?"
    NUM["x.n_units"] = str(sum(1 for d in mods.values() if variant(d)[1] not in HIDE))   # the units of the paper's tables
    NUM["x.n_units_all"] = str(len(mods))
    # clock share of an iterative unit: idle clock energy of its cycles against its energy per operation
    for m, d in mods.items():
        v = val(d)
        NUM[f"{m}.clockshare"] = sig(100 * v["eidle"] * v["cyc"] / v["e"], 2)


def write_numbers():
    with open(os.path.join(ROOT, "paper", "numbers_hw.tex"), "w") as f:
        f.write("% generated by figures/make_hw.py; do not edit. Use as \\hw{key}.\n")
        f.write("\\makeatletter\n\\providecommand{\\hw}[1]{\\@ifundefined{hw@#1}{\\textbf{??}\\@latex@warning{"
                "Hardware number #1 undefined}}{\\@nameuse{hw@#1}}}\n")
        for k in sorted(NUM):
            f.write(f"\\@namedef{{hw@{k}}}{{{NUM[k]}}}\n")
        f.write("\\makeatother\n")


def save(fig, name):
    for d in FIG:
        os.makedirs(d, exist_ok=True)
        fig.savefig(os.path.join(d, name + ".pdf"), bbox_inches="tight")
    fig.savefig(os.path.join(FIG[1], name + ".png"), bbox_inches="tight", dpi=200)
    plt.close(fig)


def figure_r1(mods):
    """Energy per evaluation against cell area of the trace units; one line per unit over its three precisions."""
    rows, lab = by_role(mods, "r1")
    if not rows:
        return
    fig, ax = plt.subplots(figsize=(3.45, 2.6))
    mark = {"tab": "o", "cc_it": "s", "cc_un": "o", "ar_it": "s", "cp_it": "s", "cp_un": "o", "cp_un_sa": "D",
            "bt": "o", "sd": "^"}
    for k in sorted(rows, key=lambda q: lab[q][0]):
        if k in HIDE:
            continue
        pts = sorted((fo, v["area"], v["e"]) for fo, (m, v) in rows[k].items())
        ls = "--" if k in ("cc_it", "cp_it", "ar_it") else "-"
        ax.plot([p[1] for p in pts], [p[2] for p in pts], ls, color=UCOL[k], lw=1.0, zorder=2)
        for fo, a, e in pts:
            ax.plot(a, e, mark[k], color=UCOL[k], ms={4: 3.0, 8: 4.5, 12: 6.0}.get(fo, 4), zorder=3,
                    mfc="white" if k in ("cc_it", "cp_it", "ar_it") else UCOL[k],
                    label=NAME[k] + (" (one step)" if k == "sd" else "") if fo == pts[0][0] else None)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Cell area (µm²)")
    ax.set_ylabel("Energy per evaluation (pJ)")
    ax.grid(True, which="major", lw=0.3, color="#cccccc")
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.45, -0.2), ncol=3, handlelength=1.6,
              columnspacing=0.8, fontsize=6.3)
    save(fig, "hw_r1_energy_area")


NAME = {"tab": "Table", "cc_it": "Cordic, iterative", "cc_un": "Cordic, unrolled", "ar_it": "Recode",
        "cp_it": "Const, iterative", "cp_un": "Const, unrolled", "cp_un_sa": "Const, shift-and-add",
        "bt": "Base2", "sd": "Shift"}
UCOL = {"tab": "#555555", "cc_it": "#1f4e9c", "cc_un": "#6baed6", "ar_it": "#ff7f0e", "cp_it": "#1b7a3a",
        "cp_un": "#74c476", "cp_un_sa": "#bcbd22", "bt": "#8c564b", "sd": "#9467bd"}


def figure_system(s):
    """Arithmetic energy of the learning rule per training example: trace units (Fo = 4) and weight-dependence units."""
    fo = 4
    top = [(NAME[k], s["r1"][k][fo]["total"], UCOL[k]) for k in s["r1"] if fo in s["r1"][k]]
    if fo in s["sd"]:
        top.append(("Shift, zero traces gated", s["sd"][fo]["gated"], UCOL["sd"]))
        top.append(("Shift, every trace clocked", s["sd"][fo]["dense"], UCOL["sd"]))
    bot = []
    for k in s["r2"]:
        for f_ in sorted(s["r2"][k]):
            bot.append((f"{NAME[k]}, {f_} bits", s["r2"][k][f_]["total"], UCOL[k]))
    if not top or not bot:
        return
    top.sort(key=lambda b: b[1])
    bot.sort(key=lambda b: b[1])
    fig, axs = plt.subplots(2, 1, figsize=(3.45, 4.3), sharex=True,
                            gridspec_kw={"height_ratios": [len(top), len(bot)], "hspace": 0.28})
    hi = max(b[1] for b in top + bot)
    for ax, bars, title in ((axs[0], top, "Trace (role R1), 4 output bits"),
                            (axs[1], bot, "Weight dependence (role R2)")):
        y = list(range(len(bars)))[::-1]
        ax.barh(y, [b[1] for b in bars], color=[b[2] for b in bars], height=0.72)
        ax.set_yticks(y)
        ax.set_yticklabels([b[0] for b in bars])
        ax.set_xscale("log")
        for yy, b in zip(y, bars):
            ax.text(b[1] * 1.1, yy, sig(b[1], 3).replace("\\,", " "), va="center", fontsize=6.3)
        ax.set_title(title, fontsize=7.5, loc="left", pad=3)
        ax.set_xlim(8, hi * 4)
        ax.tick_params(axis="y", length=0)
    axs[1].set_xlabel("Energy per training example (nJ)")
    save(fig, "hw_system")


def main():
    mods, bad = load()
    print(len(mods), "units with a passed checklist in tags", TAGS, "| failed:", sorted(bad))
    os.makedirs(TAB, exist_ok=True)
    table(mods, ("r1", "mul"), (4, 8, 12), "hw_r1.tex", "$F_o={fo}$")
    table(mods, ("r2",), (2, 4, 8), "hw_r2.tex", "$F_o={fo}$", cols=("area", "cyc", "e"))
    table(mods, ("r3",), (8, 12), "hw_r3.tex", "$F={fo}$", cols=("area", "cyc", "e"))
    table(mods, ("sq",), (8, 16), "hw_sq.tex", "$F={fo}$", cols=("area", "cyc", "e"))
    numbers_units(mods)
    s = system(mods)
    table_system(s)
    numbers_system(s)
    numbers_variants(s)
    numbers_spread()
    numbers_ratios(mods, s)
    write_numbers()
    figure_r1(mods)
    figure_system(s)
    with open(os.path.join(ROOT, "results", "hw", "PAPER_TABLE.md"), "w") as f:
        f.write("Units behind the hardware tables of the paper (generated by `figures/make_hw.py`; tags "
                + ", ".join(TAGS) + ").\n\n")
        f.write("| module | role | Fo | cells | FF | area um2 | util % | cycles/op | E_dyn pJ/op | idle pJ/cycle | "
                "leak nW | Tmin ns | checks |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|\n")
        allm = dict(mods)
        allm.update(bad)
        for m in sorted(allm, key=lambda k: (allm[k]["role"], allm[k]["fo"], variant(allm[k])[0])):
            d, v = allm[m], val(allm[m])
            f.write(f"| {m} | {d['role']} | {d['fo']} | {v['cells']} | {v['ff']} | {v['area']:.0f} | {v['util']} | "
                    f"{v['cyc']:.2f} | {v['e']:.3f} | {v['eidle']:.3f} | {v['leak']:.3f} | {v['tmin']:.2f} | "
                    f"{'pass' if m in mods else 'FAIL: ' + '; '.join(map(str, d.get('checklist_failed', [])))[:200]} |\n")
    print(open(os.path.join(ROOT, "results", "hw", "PAPER_TABLE.md")).read())
    print(open(os.path.join(ROOT, "results", "hw", "SYSTEM.md")).read())


if __name__ == "__main__":
    main()
