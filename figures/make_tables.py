"""LaTeX tables and number macros of the paper, generated from the result files so that no number is typed by hand.
Usage: python -I figures/make_tables.py   -> paper/tables/*.tex and paper/numbers.tex
A table is skipped when its input is missing.
"""
import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAB = os.path.join(ROOT, "paper", "tables")
os.makedirs(TAB, exist_ok=True)
NUM = {}          # macro name -> text


def paired(camp):
    p = os.path.join(ROOT, "results", camp, "paired.json")
    return json.load(open(p)) if os.path.exists(p) else {}


def cell(e, bonf):
    """Paired difference in points; bold when it is significant after the Bonferroni correction."""
    if not e or "diff" not in e:
        return "--"
    s = f"{e['diff']:+.1f}"
    s = "0.0" if s in ("+0.0", "-0.0") else s.replace("-", "$-$").replace("+", "$+$")
    return f"\\textbf{{{s}}}" if e["p"] < bonf else s


N_TESTS = [0]     # number of paired comparisons over all campaigns of the paper (set in main)


def pm(x):
    """A difference in points with its sign, for the text: +0.2, -0.3, 0.0."""
    t = f"{x:+.1f}"
    return "0.0" if t in ("+0.0", "-0.0") else t.replace("-", "$-$").replace("+", "$+$")


def table_accuracy(pj):
    """Accuracy difference to floating point for every trace unit and precision, both rules."""
    n_tests = N_TESTS[0]
    bonf = 0.05 / max(n_tests, 1)
    NUM["ntests"] = str(n_tests)
    rows = [("lut", "\\Tab"), ("c1min", "\\Cc, smallest"), ("c1def", "\\Cc, default"), ("c2min", "\\Ar"),
            ("c3full", "\\Cp, full constants"), ("c3t2", "\\Cp, 2-term constants"),
            ("c3t3", "\\Cp, 3-term constants"), ("b4min", "\\Bt")]
    with open(os.path.join(TAB, "accuracy.tex"), "w") as f:
        f.write("\\begin{tabular}{@{}l rrrrr c rrr@{}}\n\\toprule\n"
                " & \\multicolumn{5}{c}{Rule \\eqref{eq:expw}, $F_o$} & & \\multicolumn{3}{c}{Rule \\eqref{eq:power}, $F_o$}\\\\\n"
                "\\cmidrule(lr){2-6}\\cmidrule(l){8-10}\n"
                "Trace unit & 2 & 3 & 4 & 6 & 8 & & 3 & 4 & 6\\\\\n\\midrule\n")
        for key, lab in rows:
            a = [cell(pj.get(f"E_{key}_fo{fo}"), bonf) for fo in (2, 3, 4, 6, 8)]
            b = [cell(pj.get(f"P_{key}_fo{fo}"), bonf) for fo in (3, 4, 6)]
            f.write(f"{lab} & " + " & ".join(a) + " & & " + " & ".join(b) + "\\\\\n")
        f.write("\\midrule\n")
        for bias, lab in (("+0.25", "\\Tab, rounded $0.25$\\,LSB up"), ("-0.25", "\\Tab, rounded $0.25$\\,LSB down")):
            a = ["--", cell(pj.get(f"E_lutbias{bias}_fo3"), bonf), cell(pj.get(f"E_lutbias{bias}_fo4"), bonf), "--", "--"]
            b = [cell(pj.get(f"P_lutbias{bias}_fo3"), bonf), "--", "--"]
            f.write(f"{lab} & " + " & ".join(a) + " & & " + " & ".join(b) + "\\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n")
    import statistics
    hw = [(e["ci"][1] - e["ci"][0]) / 2 for k, e in pj.items() if "ci" in e and k[:2] in ("E_", "P_")
          and abs(e["diff"]) < 3]
    NUM["cihalf"] = f"{statistics.median(hw):.1f}"
    for rule in ("E", "P"):
        e = pj.get(f"{rule}_float")
        if e:
            NUM[f"ref{rule}"] = f"{e['mean']:.1f}"
            NUM[f"ref{rule}sd"] = f"{e['sd']:.1f}"
            NUM["nseeds"] = str(e["n"])


def table_shift(pj):
    n_tests = N_TESTS[0]
    bonf = 0.05 / max(n_tests, 1)
    with open(os.path.join(TAB, "shift.tex"), "w") as f:
        f.write("\\begin{tabular}{@{}l rrrr c r@{}}\n\\toprule\n"
                " & \\multicolumn{4}{c}{Rule \\eqref{eq:expw}, fraction bits} & & Rule \\eqref{eq:power}\\\\\n"
                "\\cmidrule(lr){2-5}\\cmidrule(l){7-7}\n"
                "Decrement rounded & 6 & 8 & 10 & 12 & & 8\\\\\n\\midrule\n")
        for rnd, lab in (("floor", "down"), ("round", "to nearest"), ("ceil", "up")):
            a = [cell(pj.get(f"E_b2{rnd}_w{w}"), bonf) for w in (6, 8, 10, 12)]
            f.write(f"{lab} & " + " & ".join(a) + " & & " + cell(pj.get(f"P_b2{rnd}_w8"), bonf) + "\\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n")


def table_ablation(pj, pw, ph=None):
    """ph: campaign E11 (the weight-dependence units exactly as laid out, and pairs of units)."""
    n_tests = N_TESTS[0]
    bonf = 0.05 / max(n_tests, 1)
    ph = ph or {}

    def line(lab, key, src=None):
        e = (pj if src is None else src).get(key)
        if not e:
            return ""
        d = cell(e, bonf) if "diff" in e else "--"
        return f"{lab} & {e['mean']:.1f} & {d}\\\\\n"

    with open(os.path.join(TAB, "ablation.tex"), "w") as f:
        f.write("\\begin{tabular}{@{}p{0.63\\columnwidth} rr@{}}\n\\toprule\n"
                "Configuration & Acc. (\\%) & Diff.\\\\\n\\midrule\n")
        f.write(line("Floating-point reference", "E_float"))
        f.write("\\multicolumn{3}{@{}l}{\\emph{Trace decay (role R1)}}\\\\\n")
        f.write(line("\\quad Box kernel, no exponential", "E_rect"))
        f.write(line("\\quad $2^{x}$ in place of $e^{x}$, $8$ bits", "E_pow2sub_fo8"))
        f.write(line("\\quad $2^{\\lfloor x\\rfloor}$, shifts only", "E_pow2stair_fo8"))
        f.write(line("\\quad \\Bt{} with linear fraction, $8$ bits", "E_b4lin_fo8"))
        f.write("\\multicolumn{3}{@{}l}{\\emph{Weight dependence (role R2)}}\\\\\n")
        for fo in (2, 4, 8):
            f.write(line(f"\\quad \\Tab{{}}, ${fo}$ bits", f"E_wlut_fo{fo}"))
        for key, lab in (("wc1min", "\\Cc{}"), ("wc2min", "\\Ar{}"), ("wc3full", "\\Cp{}")):
            for fo in (4, 8):
                f.write(line(f"\\quad {lab}, ${fo}$ bits", f"E_{key}_fo{fo}", ph))
        f.write(line("\\quad $2^{x}$ in place of $e^{x}$, $8$ bits", "E_wpow2sub_fo8"))
        f.write(line("\\quad No weight dependence ($\\beta=0$)", "E_beta0"))
        f.write("\\multicolumn{3}{@{}l}{\\emph{Both units}}\\\\\n")
        f.write(line("\\quad \\Tab{} $4$ bits and \\Tab{} $2$ bits", "E_lut4_wlut2"))
        f.write(line("\\quad \\Tab{} $8$ bits and \\Tab{} $8$ bits", "E_lut8_wlut8", ph))
        for key, lab in (("c1min{fo}_wc1min{fo}", "\\Cc{}"), ("c2min{fo}_wc2min{fo}", "\\Ar{}")):
            for fo in (4, 8):
                f.write(line(f"\\quad {lab} and {lab}, ${fo}$ bits", "E_" + key.format(fo=fo), ph))
        f.write(line("\\quad \\Sd{} $8$ bits and \\Tab{} $2$ bits", "E_b2ceil_w8_wlut2"))
        f.write(line("\\quad \\Tab{} $4$ bits and $\\beta=0$", "E_lut4_beta0"))
        f.write("\\bottomrule\n\\end{tabular}\n")
    for k, name in (("E_c1min4_wc1min4", "bothCcA"), ("E_c1min8_wc1min8", "bothCcB"), ("E_c2min4_wc2min4", "bothArA"),
                    ("E_c2min8_wc2min8", "bothArB")):
        if k in ph:
            NUM[name] = pm(ph[k]["diff"])
    if "E_lut4_wlut2" in pj:
        NUM["bothTab"] = pm(pj["E_lut4_wlut2"]["diff"])
    # Wu's leak-free counter trace: best learning rate over E6 and E8
    best = None
    for src in (pj, pw):
        for k, e in src.items():
            if k.startswith("W_count_eta") and (best is None or e["mean"] > best[1]["mean"]):
                best = (k, e)
    if best and pj.get("E_float"):
        NUM["wuloss"] = f"{pj['E_float']['mean'] - best[1]['mean']:.1f}"
    if best:
        NUM["wucount"] = f"{best[1]['mean']:.1f}"
        NUM["wucounteta"] = best[0].split("eta")[1]


def table_units():
    """Settings, maximum error and mean error of the trace units (role r1) at 4 and 8 output bits."""
    p = os.path.join(ROOT, "results", "units", "units.csv")
    if not os.path.exists(p):
        return
    rows = {(r["role"], int(r["fo"]), r["method"]): r for r in csv.DictReader(open(p))}
    order = [("B1 table", "\\Tab"), ("C1 CORDIC (smallest)", "\\Cc, smallest"),
             ("C1 CORDIC (default)", "\\Cc, default"), ("C2 recoding CORDIC (smallest)", "\\Ar"),
             ("C3 constants, full", "\\Cp, full constants"), ("C3 constants, fewest terms", "\\Cp, fewest terms"),
             ("B4 base-2 with table", "\\Bt"), ("B2 shift decay (floor)", "\\Sd, rounded down"),
             ("B2 shift decay (ceil)", "\\Sd, rounded up")]

    def work(r):
        w, m = r["work"], r["method"]
        if m.startswith("B1"):
            return w.split(" non-zero")[0] + " entries"
        if m.startswith("C1"):
            return w.split(" iterations")[0] + " iterations"
        if m.startswith("C2"):
            return f"{float(w.split(' steps')[0]):.1f} steps ($\\le${w.split('average, ')[1].split(' at most')[0]})"
        if m.startswith("C3"):
            n = w.split(" constants")[0]
            return f"{w.split('of ')[1].split(' term')[0]} terms each" if " of " in w else f"{n} constants"
        if m.startswith("B4"):
            return w.split(" entries")[0] + " entries"
        if m.startswith("B2"):
            return w.split("register ")[1].split(" fraction")[0] + "-bit register"
        return w

    def sgn(v):
        v = float(v)
        return ("$+$" if v > 0 else "$-$" if v < 0 else "") + f"{abs(v):.2f}"

    with open(os.path.join(TAB, "units.tex"), "w") as f:
        f.write("\\begin{tabular}{@{}l l r l r@{}}\n\\toprule\n"
                " & \\multicolumn{2}{c}{$F_o=4$} & \\multicolumn{2}{c}{$F_o=8$}\\\\\n"
                "\\cmidrule(lr){2-3}\\cmidrule(l){4-5}\n"
                "Unit & Work & Bias & Work & Bias\\\\\n\\midrule\n")
        for key, lab in order:
            a, b = rows.get(("r1", 4, key)), rows.get(("r1", 8, key))
            if not a or not b:
                continue
            f.write(f"{lab} & {work(a)} & {sgn(a['bias_2tau'])} & {work(b)} & {sgn(b['bias_2tau'])}\\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n")


def table_neuron():
    """Izhikevich neuron, 24-bit word: shift of the last spike after 1 s, per firing pattern."""
    p = os.path.join(ROOT, "results", "neuron", "results.json")
    if not os.path.exists(p):
        return
    m = json.load(open(p))["metrics"]
    pats = ["RS", "IB", "CH", "FS", "LTS"]

    def ms(v):
        return "0" if abs(v) < 1e-9 else (("$+$" if v > 0 else "$-$") + f"{abs(v):.2f}".rstrip("0").rstrip("."))

    with open(os.path.join(TAB, "neuron.tex"), "w") as f:
        f.write("\\begin{tabular}{@{}l rrrrr@{}}\n\\toprule\nSquare & RS & IB & CH & FS & LTS\\\\\n\\midrule\n")
        f.write("Exact, against floating point & " + " & ".join(
            ms(m[q]["fx16_exact"]["vs_float"]["last_shift_ms"]) for q in pats) + "\\\\\n\\midrule\n")
        for n in (6, 8, 10, 12):
            f.write(f"CORDIC, $n={n}$ & " + " & ".join(
                ms(m[q][f"fx16_cordic_n{n}"]["vs_fixed_exact"]["last_shift_ms"]) for q in pats) + "\\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n")


def thin(x):
    """An integer for the text, with thin spaces between groups of three digits from five digits on."""
    t = f"{x:,.0f}"
    return t.replace(",", "\\,") if len(t.replace(",", "")) >= 5 else t.replace(",", "")


def numbers_events(pj):
    e = pj.get("E_float")
    if e:
        ev = e["events_per_example"]
        NUM["evPre"] = thin(ev["pre_eval"])
        NUM["evPreLive"] = thin(ev["pre_eval_live"])
        NUM["evPost"] = f"{ev['post_learn']:.1f}"
        NUM["evRead"] = thin(ev["post_read"])
        NUM["evReadLive"] = thin(ev["post_read_live"])
        NUM["evSteps"] = thin(ev["steps"])
        NUM["evWeval"] = thin(ev["w_eval"])
        NUM["xmax"] = f"{e['xmax']:.1f}"
    s = pj.get("E_b2ceil_w8")
    if s:
        NUM["evDecayNz"] = thin(s["events_per_example"]["decay_nz"])
        NUM["evDecayDense"] = thin(784 * s["events_per_example"]["steps"])


def write_numbers():
    with open(os.path.join(ROOT, "paper", "numbers.tex"), "w") as f:
        f.write("% generated by figures/make_tables.py; do not edit\n")
        for k in sorted(NUM):
            f.write(f"\\newcommand{{\\num{k}}}{{{NUM[k]}}}\n")
    print("numbers:", NUM)


def main():
    pj = paired("e6_paper")
    pw = paired("e8_wu")
    pt = paired("e9_tau")
    if pt:
        for rule in ("E", "P"):
            for tau in (18, 20):
                NUM[f"tau{rule}{'a' if tau == 18 else 'b'}"] = f"{-pt[f'{rule}_tau{tau}']['diff']:.1f}"
    p4 = paired("e7_n400")
    if p4:
        NUM["refEbig"] = f"{p4['E_float']['mean']:.1f}"
        NUM["refPbig"] = f"{p4['P_float']['mean']:.1f}"
        NUM["nseedsbig"] = str(p4["E_float"]["n"])
    ps, ph = paired("e10_shiftw"), paired("e11_hwunits")
    N_TESTS[0] = sum(1 for src in (pj, ps, ph) for e in src.values() if "diff" in e)
    for w, name in ((9, "shiftWa"), (13, "shiftWb")):      # the register widths of the laid-out shift-decay units
        e = ps.get(f"E_b2ceil_w{w}")
        if e:
            NUM[name] = pm(e["diff"])
    if pj:
        table_accuracy(pj)
        table_shift(pj)
        table_ablation(pj, pw, ph)
        numbers_events(pj)
    table_units()
    table_neuron()
    write_numbers()


if __name__ == "__main__":
    main()
