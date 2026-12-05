#!/usr/bin/env python3
"""Runs the Izhikevich neuron (neuron/izh.py) for the five patterns of Izhikevich 2003 in every arithmetic variant and
writes results/neuron/: RESULTS.md, results.json (all numbers and spike times), results.csv (the metrics, flat),
operands_v_F8.json and operands_v_F16.json (the operand stream of the square unit for the power measurement).

Light: a few seconds on one core.  Run: .venv/bin/python -I neuron/run_izh.py
"""
import csv
import datetime
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import izh  # noqa: E402
from izh import MU, ROOT  # noqa: E402

OUT = os.path.join(ROOT, "results", "neuron")
NS = {8: (6, 8), 16: (6, 8, 10, 12)}          # n_frac <= F
NS_FLOAT = (6, 8, 10, 12)
OPERAND_STEPS = 4000
METRICS = ("errt_pct", "isi_err_pct", "last_shift_ms", "nrmsd_pct", "nrmsd_1s_pct")

# Heidarpur et al. 2019, Table I, p. 2655 (per cent): (ERRT, NRMSD) for "Ton. Spiking" and "Reg. Bursting"
PAPER_TABLE1 = {
    "IZHCOR6": ((0.2549, 0.0034), (0.0000, 0.0705)),
    "IZHCOR8": ((0.2049, 0.0006), (0.0000, 0.0136)),
    "IZHCOR10": ((0.1025, 0.0001), (0.0000, 0.0082)),
    "IZHCOR12": ((0.0000, 0.0000), (0.0000, 0.0063)),
    "IZHCOR6, FPGA implementation": ((0.0191, 0.3951), (0.0000, 2.0631)),
}


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def fmt(x, nd=4):
    return "-" if x is None else ("%.*f" % (nd, x))


def run_all():
    runs = {}
    for pat, p in izh.PATTERNS.items():
        r = {"float": izh.run_float(p)}
        for n in NS_FLOAT:
            r["float_cordic_n%d" % n] = izh.run_float(p, n)
        for f in (8, 16):
            r["fx%d_exact" % f] = izh.run_fixed(p, f)
            r["fx%d_exact_floor" % f] = izh.run_fixed(p, f, rounding="floor")
            r["fx%d_exact_P32" % f] = izh.run_fixed(p, f, const_frac=32)
            for n in NS[f]:
                r["fx%d_cordic_n%d" % (f, n)] = izh.run_fixed(p, f, n)
                r["fx%d_cordic_n%d_ge" % (f, n)] = izh.run_fixed(p, f, n, tie="ge")
        runs[pat] = r
    return runs


def all_metrics(runs):
    met = {}
    for pat, r in runs.items():
        m = {}
        for name, run in r.items():
            e = {"vs_float": izh.metrics(r["float"], run)}
            if name.startswith("fx"):
                f = int(name[2:].split("_")[0])
                e["vs_fixed_exact"] = izh.metrics(r["fx%d_exact" % f], run)
            e["spike_steps"] = [int(s) for s in run["spikes"]]
            m[name] = e
        met[pat] = m
    return met


def write_operands(runs):
    info = {}
    for f in (8, 16):
        ops = runs["RS"]["fx%d_exact" % f]["operands"][izh.I_ON_STEP:izh.I_ON_STEP + OPERAND_STEPS]
        nb = MU.in_width(f)
        d = {"what": "operand stream of the square unit: the v codes that enter it in consecutive time steps of the "
                     "regular-spiking run (first %d steps from the current step at 100 ms)" % OPERAND_STEPS,
             "source": "neuron/run_izh.py: fixed-point neuron Q8.%d with the exact square (the same stream for "
                       "every unit), pattern RS, I = %d, dt = %g ms" % (f, izh.I_AMP, izh.DT_MS),
             "F": f, "NB": nb, "format": "codes: signed integers, v = code / 2^%d; bus: the same as %d-bit two's "
                                         "complement patterns (code mod 2^%d), the units' input n" % (f, nb, nb),
             "first_step": izh.I_ON_STEP, "count": int(ops.size),
             "min": int(ops.min()), "max": int(ops.max()), "mean_value": float(ops.mean() / (1 << f)),
             "distinct": int(len(set(ops.tolist()))),
             "spikes_in_window": int(sum(izh.I_ON_STEP <= s < izh.I_ON_STEP + OPERAND_STEPS
                                         for s in runs["RS"]["fx%d_exact" % f]["spikes"])),
             "codes": [int(c) for c in ops], "bus": [int(c) for c in MU.to_bus(ops, nb)]}
        path = os.path.join(OUT, "operands_v_F%d.json" % f)
        with open(path, "w") as fh:
            json.dump(d, fh)
        info[f] = {k: d[k] for k in ("count", "min", "max", "mean_value", "distinct", "spikes_in_window")}
    return info


def isi_cell(a):
    """Mean ISI error; a star when the spike counts differ (the pairing by index is then meaningless)."""
    return fmt(a["isi_err_pct"]) + ("*" if a["spikes"] != a["spikes_ref"] else "")


def table(L, met, f):
    L.append("| pattern | arithmetic | spikes | ERRT % | mean ISI error % | last-spike shift ms | NRMSD % | "
             "NRMSD 1 s % | vs fixed exact: ERRT % | ISI % | last shift ms | NRMSD % | NRMSD 1 s % |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for pat in izh.PATTERNS:
        m = met[pat]
        first = m["float"]["spike_steps"]
        L.append("| %s | float64 (reference) | %d | first interval %d steps | | | | | | | | | |"
                 % (pat, len(first), first[1] - first[0]))
        names = ["fx%d_exact" % f] + ["fx%d_cordic_n%d" % (f, n) for n in NS[f]]
        for name in names:
            a = m[name]["vs_float"]
            lab = "fixed, exact square" if name.endswith("exact") else "fixed, CORDIC n = %s" % name.split("_n")[1]
            row = "| %s | %s | %d | %s | %s | %s | %s | %s |" % (
                pat, lab, a["spikes"], fmt(a["errt_pct"]), isi_cell(a), fmt(a["last_shift_ms"], 3),
                fmt(a["nrmsd_pct"]), fmt(a["nrmsd_1s_pct"], 3))
            if name.endswith("exact"):
                row += " | | | | |"
            else:
                b = m[name]["vs_fixed_exact"]
                row += " %s | %s | %s | %s | %s |" % (fmt(b["errt_pct"]), isi_cell(b), fmt(b["last_shift_ms"], 3),
                                                    fmt(b["nrmsd_pct"]), fmt(b["nrmsd_1s_pct"], 3))
            L.append(row)
    L.append("")
    L.append("\\* different spike counts: the intervals are paired by index, so this value says nothing.")
    L.append("")


def table_float(L, met):
    L.append("| pattern | arithmetic | spikes | ERRT % | mean ISI error % | last-spike shift ms | NRMSD % | "
             "NRMSD 1 s % |")
    L.append("|---|---|---|---|---|---|---|---|")
    for pat in izh.PATTERNS:
        for n in NS_FLOAT:
            a = met[pat]["float_cordic_n%d" % n]["vs_float"]
            L.append("| %s | float64, CORDIC n = %d | %d | %s | %s | %s | %s | %s |" % (
                pat, n, a["spikes"], fmt(a["errt_pct"]), isi_cell(a), fmt(a["last_shift_ms"], 3),
                fmt(a["nrmsd_pct"]), fmt(a["nrmsd_1s_pct"], 3)))
    L.append("")


def sensitivity(met):
    """Numbers for the sensitivity statements: floor rounding, 32-bit constants, the tie rule."""
    out = {}
    for f in (8, 16):
        out["floor_F%d" % f] = {p: met[p]["fx%d_exact_floor" % f]["vs_float"] for p in met}
        out["P32_F%d" % f] = {p: met[p]["fx%d_exact_P32" % f]["vs_fixed_exact"] for p in met}
        out["tie_ge_F%d" % f] = {p: {n: met[p]["fx%d_cordic_n%d_ge" % (f, n)]["vs_fixed_exact"] for n in NS[f]}
                                 for p in met}
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    runs = run_all()
    met = all_metrics(runs)
    ops_info = write_operands(runs)
    sens = sensitivity(met)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    meta = dict(date=stamp, dt_ms=izh.DT_MS, steps=izh.T_STEPS, current_step=izh.I_ON_STEP, I=izh.I_AMP,
                const_frac=izh.CONST_FRAC, patterns=izh.PATTERNS, n_frac=NS, model_sha256=sha(MU.__file__),
                izh_sha256=sha(izh.__file__), paper_table1_pct=PAPER_TABLE1, operands=ops_info)
    with open(os.path.join(OUT, "results.json"), "w") as fh:
        json.dump(dict(meta=meta, metrics=met, sensitivity=sens), fh, indent=1)
    with open(os.path.join(OUT, "results.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["pattern", "variant", "reference", "spikes", "spikes_ref", "first_shift_ms"] + list(METRICS))
        for pat in met:
            for name, e in met[pat].items():
                for refname in ("vs_float", "vs_fixed_exact"):
                    if refname in e:
                        a = e[refname]
                        w.writerow([pat, name, refname[3:], a["spikes"], a["spikes_ref"], a["first_shift_ms"]] +
                                   [a[k] for k in METRICS])
    report(met, sens, meta)
    print("wrote %s: RESULTS.md, results.json, results.csv, operands_v_F8.json, operands_v_F16.json"
          % os.path.relpath(OUT, ROOT))


def report(met, sens, meta):
    first = {p: met[p]["float"]["spike_steps"][1] - met[p]["float"]["spike_steps"][0] for p in met}

    def shifts(f, key, names=None):
        """'RS +2.125, IB ...': last-spike shifts in ms of one variant, per pattern."""
        return ", ".join("%s %+.3f" % (p, met[p][key % f]["vs_fixed_exact" if "cordic" in key else "vs_float"]
                                       ["last_shift_ms"]) for p in (names or met))

    def nrm(key, pats):
        return "; ".join("%s %s" % (p, " / ".join(fmt(met[p][key % n]["vs_float"]["nrmsd_pct"]) for n in NS_FLOAT))
                         for p in pats)

    fl8, fl16, p32 = sens["floor_F8"], sens["floor_F16"], sens["P32_F16"]
    L = ["# Izhikevich neuron with the CORDIC square: neuron-level effect", ""]
    L.append("Generated by `neuron/run_izh.py` on %s (models `neuron/izh.py`, `model/mult_units.py` sha256 `%s`). "
             "All numbers and all spike times: `results.json`; the metrics as a flat table: `results.csv`."
             % (meta["date"], meta["model_sha256"][:16]))
    L.append("")
    L.append("## Setup")
    L.append("")
    L.append("- **Model** (Izhikevich 2003): v' = 0.04v² + 5v + 140 − u + I, u' = a(bv − u); when v ≥ 30 mV: v ← c, "
             "u ← u + d. Forward Euler, dt = 2^−3 ms, 8000 steps (1 s). I = 0 for the first 100 ms, then I = 10. "
             "Start: v = −65, u = bv.")
    L.append("- **Patterns** (Izhikevich 2003, Fig. 2): " + "; ".join(
        "%s (%s) a = %g, b = %g, c = %g, d = %g" % (k, izh.PATTERN_NAMES[k], p["a"], p["b"], p["c"], p["d"])
        for k, p in izh.PATTERNS.items()) + ".")
    L.append("- **One step**, in the same order in every arithmetic: z = square(v[n]); "
             "v_new = v[n] + dt·(0.04z + 5v[n] + 140 − u[n] + I[n]); u_new = u[n] + dt·a·(b·v[n] − u[n]). "
             "If v_new ≥ 30: a spike at step n, the recorded sample is 30, v[n+1] = c, u[n+1] = u_new + d. "
             "So the v that enters the square unit is always below 30.")
    L.append("- **Arithmetics:**")
    L.append("  1. float64 with the exact square: the reference.")
    L.append("  2. Fixed point, Q8.F for v and u (F = 8: 16-bit word; F = 16: 24-bit word), with the exact square "
             "(M2 and M3 of `specs/mult_units.md`: (v·v) >> F).")
    L.append("  3. The same fixed point with the CORDIC square M1, n = 6, 8 for F = 8 and n = 6, 8, 10, 12 for "
             "F = 16 (M1 needs n ≤ F, so n = 10 and 12 do not exist in the 16-bit word); 13, 15, 17 and 19 "
             "iterations.")
    L.append("  4. Extra, not a hardware variant: float64 with the paper's Fig. 1 in float64. This is most likely "
             "what the paper's \"computer simulation\" was (its NRMSD of the square function is reproduced this "
             "way, `specs/mult_units.md` property 5).")
    L.append("- **Constants in fixed point** (the same in 2 and 3, so only the square differs): exact, not short "
             "shift-and-add sums. 5v = 4v + v; 140, I, c, d and 30 are exact codes; dt is a shift by 3. 0.04, a "
             "and b are binary fractions with %d fraction bits (rounded to nearest, relative error below 10^−6), "
             "multiplied exactly. All partial sums keep their full precision, and each state update is rounded "
             "once, to nearest: dv = (K04·z + ((5v + 140·2^F − u + I) << 24) + 2^26) >> 27 and "
             "du = (KA·(KB·v − (u << 24)) + 2^50) >> 51. Heidarpur 2019 uses short shift-and-add sums for the "
             "constants, but the terms are not given; such a sum adds its own coefficient error to every variant "
             "alike (0.04 ≈ 2^−5 + 2^−7 + 2^−10 is 0.1 %% high)." % meta["const_frac"])
    L.append("- **Metrics**, against the float64 reference; for the CORDIC rows also against the fixed-point "
             "neuron with the exact square of the same word length (right-hand columns; this isolates the square):")
    L.append("  - **ERRT**, as the paper defines it (p. 2653, Eq. 5): \"ERRT = |(Δtc − Δto) / Δto| × 100, "
             "Δt = ts2 − ts1, where Δtc, and Δto are time intervals between the second (ts2) and first spike "
             "(ts1), for CORDIC and original model, respectively.\"")
    L.append("  - **Mean ISI error**: mean of |ISIc − ISIo| / ISIo × 100 over all intervals of the second, paired "
             "by index.")
    L.append("  - **Last-spike shift**: spike time of the variant minus the reference, for the last spike both "
             "runs have (ms; positive = later).")
    L.append("  - **NRMSD**, as the paper defines it (p. 2653, Eqs. 6–7: RMSD = sqrt(Σ(vc(n) − vo(n))² / n), "
             "NRMSD = RMSD / (vmax − vmin), \"Vmax and Vmin are the maximum and minimum values of Vo in its "
             "domain\"; p. 2654: \"first two spikes were synced as shown in Fig. 6 and thereafter NRMSD was "
             "evaluated for the half of time interval between these two spikes\"). Our reading: the first spikes "
             "of the two runs are aligned, the window is floor(Δto / 2) samples from the first spike, and the "
             "range is that of the reference in the window. In per cent, as the paper's table.")
    L.append("  - **NRMSD 1 s**: Eqs. 6–7 on the whole second without aligning.")
    L.append("- **Resolution.** Spike times are multiples of dt = 0.125 ms. ERRT can only be a multiple of "
             "100 / (first interval in steps): " + ", ".join("%s %.2f %%" % (p, 100.0 / first[p]) for p in met)
             + ". One spike that moves by one sample changes v there by up to 95 mV, so NRMSD 1 s jumps to several "
             "per cent as soon as any spike moves.")
    L.append("")
    for f in (8, 16):
        L.append("## Word length %d bits (Q8.%d)" % (8 + f, f))
        L.append("")
        table(L, met, f)
    L.append("## float64 with the CORDIC square in float64 (the paper's kind of simulation; not a hardware variant)")
    L.append("")
    table_float(L, met)
    L.append("## What the tables show")
    L.append("")
    L.append("1. **24-bit word, exact square.** The fixed-point neuron reproduces the float64 reference: RS, IB "
             "and CH have identical spike times; FS and LTS end %s ms from the reference."
             % " and ".join("%+.3f" % met[p]["fx16_exact"]["vs_float"]["last_shift_ms"] for p in ("FS", "LTS")))
    L.append("2. **24-bit word, CORDIC square** (last-spike shift against the exact-square neuron, ms):")
    for n in NS[16]:
        L.append("   - n = %d: %s." % (n, shifts(16, "fx%%d_cordic_n%d" % n)))
    L.append("   n = 6 changes every pattern. From n = 8 on RS and IB are identical to the exact-square neuron; CH "
             "needs n = 12 for that. FS and LTS never become identical, because of the one-step moves of item 4 "
             "(about 1 ms); LTS is at that floor from n = 8 on, FS (the fastest pattern) still moves about twice "
             "as much at n = 8 and 10 and is at the floor at n = 12.")
    L.append("3. **16-bit word.** The word length, not the square, sets the accuracy. The exact-square neuron "
             "itself is far from float64 (last spike: %s ms; the first interval of RS is %s %% longer; CH and FS have "
             "one spike less). The CORDIC rows lie in the same band; against the exact-square neuron they shift "
             "the last spike by %s ms (n = 6) and %s ms (n = 8), with a different spike count for FS and LTS at "
             "n = 6. The reason for the 16-bit behaviour is the recovery variable: its increment a·dt·(bv − u) "
             "is below half an LSB whenever |bv − u| < 0.78, so u stops there."
             % (shifts(8, "fx%d_exact"), fmt(met["RS"]["fx8_exact"]["vs_float"]["errt_pct"], 1),
                shifts(8, "fx%d_cordic_n6"), shifts(8, "fx%d_cordic_n8")))
    L.append("4. **The floor of these metrics.** A spike is the first step with v_new ≥ 30, and the reset forgets "
             "by how much. A change of one LSB can move a spike by one step, and for FS and LTS such one-step "
             "moves happen between any two arithmetics: float64 against the 24-bit exact-square neuron (item 1), "
             "and 24-bit against 32-bit constants in the 24-bit neuron (last spike: %s ms). So differences of "
             "about 1 ms in FS and LTS are not an effect of the square. The mean ISI error of FS is about 1 %% "
             "in every row for the same reason: its intervals alternate between two neighbouring step counts, "
             "and after one one-step move the two runs alternate out of phase."
             % ", ".join("%s %+.3f" % (p, p32[p]["last_shift_ms"]) for p in met))
    L.append("5. **n = 6 delays the spikes of RS, IB and CH**, in float64 as in fixed point. The mean error of "
             "the CORDIC square is zero, so this is not a bias. Our explanation: the error is a sawtooth in v "
             "with period 2^(1−n) mV and amplitude |v|·2^−n. Before each spike v creeps towards the threshold by "
             "less than one period per step, so it meets the worst point of the sawtooth and waits until the "
             "recovery variable has moved the threshold past it. This is consistent with the sign, with the "
             "unchanged time of the first spike and with the fast decrease with n, but we did not test it "
             "further.")
    L.append("6. **Sensitivity.** Truncating instead of rounding the two state updates: the 16-bit neuron fails "
             "(RS: %d spikes, last spike %+.1f ms; LTS: %d spikes), the 24-bit neuron does not change for RS and "
             "IB (CH %+.3f, FS %+.3f, LTS %+.3f ms). The sign-bit comparison (x ≥ 0) instead of x > 0 in M1 gives "
             "effects of similar size in the 24-bit neuron, except that FS moves more at n = 8 and 10: largest "
             "last-spike shift over the five patterns %s ms against %s ms for x > 0 (FS is the largest from "
             "n = 8 on; all numbers in `results.json`, `sensitivity`). So FS needs n = 12 with either rule."
             % (fl8["RS"]["spikes"], fl8["RS"]["last_shift_ms"], fl8["LTS"]["spikes"],
                fl16["CH"]["last_shift_ms"], fl16["FS"]["last_shift_ms"], fl16["LTS"]["last_shift_ms"],
                ", ".join("%.3f (n = %d)" % (max(abs(sens["tie_ge_F16"][p][n]["last_shift_ms"]) for p in met), n)
                          for n in NS[16]),
                ", ".join("%.3f" % max(abs(met[p]["fx16_cordic_n%d" % n]["vs_fixed_exact"]["last_shift_ms"])
                                       for p in met) for n in NS[16])))
    L.append("")
    L.append("## Comparison with the paper's Table I (p. 2655)")
    L.append("")
    L.append("The paper's values, in per cent, for \"Ton. Spiking\" and \"Reg. Bursting\":")
    L.append("")
    L.append("| model | ERRT, tonic spiking | NRMSD, tonic spiking | ERRT, regular bursting | NRMSD, regular "
             "bursting |")
    L.append("|---|---|---|---|---|")
    for k, ((e1, n1), (e2, n2)) in PAPER_TABLE1.items():
        L.append("| %s | %.4f | %.4f | %.4f | %.4f |" % (k, e1, n1, e2, n2))
    L.append("")
    L.append("- **What agrees.** The size and the trend of the aligned NRMSD. Ours, float64 with the CORDIC "
             "square, n = 6 / 8 / 10 / 12, in per cent: %s. The paper: tonic spiking 0.0034 / 0.0006 / 0.0001 / "
             "0.0000, regular bursting 0.0705 / 0.0136 / 0.0082 / 0.0063. Both fall with n, roughly by the factor 4 "
             "per two iterations by which the error of the square falls (ours 4 to 5 on average, the paper's "
             "tonic spiking about 6, its regular bursting about 2), and both say that n = 12 cannot be told from "
             "the exact square."
             % nrm("float_cordic_n%d", ("RS", "IB", "CH")))
    L.append("- **ERRT cannot be compared.** The paper's non-zero values are 1/976 and 2/976 (0.1025 %% and "
             "0.2049 %%; 0.2549 %% is 2.49/976, not a whole number of steps), which is consistent with a first interval of 976 time "
             "steps. Ours has %d steps for RS, so one step is already %.2f %%. Our ERRT is 0 in every 24-bit and "
             "float64 row, which only says that the first interval changed by less than one step of 0.125 ms."
             % (first["RS"], 100.0 / first["RS"]))
    L.append("- **What the paper does not state, so that no closer comparison is possible:** the time step "
             "(only \"small step sizes\", p. 2656); the input current; the parameters a, b, c, d of \"tonic "
             "spiking\" and \"regular bursting\" (these are names from Izhikevich 2004, not the five patterns of "
             "Izhikevich 2003 used here; RS is the nearest to tonic spiking, CH and IB to bursting); the arithmetic "
             "of the computer simulation (the word of 16 integer and 14 fraction bits, p. 2656, is given for the "
             "FPGA); and the exact NRMSD window.")
    L.append("- **The FPGA row** (IZHCOR6: ERRT 0.0191 %, NRMSD 0.3951 % and 2.0631 %) cannot be compared with "
             "anything here: the FPGA trace \"is scaled and an offset was added to it for closer behavior to the "
             "simulation\" (caption of Fig. 15, p. 2658). Its ERRT is smaller and its NRMSD 30 to 120 times "
             "larger than the simulation's of the same model.")
    L.append("")
    L.append("## Operand streams for the power measurement")
    L.append("")
    L.append("`operands_v_F8.json` and `operands_v_F16.json`: the v codes that enter the square unit in the "
             "regular-spiking run of the fixed-point neuron with the exact square, steps %d to %d (the first %d "
             "steps from the current step; %d spikes fall in the window). `codes` are signed (v = code / 2^F), "
             "`bus` the same values as two's complement bit patterns for the units' input `n`. The same stream is "
             "meant for all three units. v stays between %.2f and %.2f in this window, so the upper input bits "
             "toggle little."
             % (izh.I_ON_STEP, izh.I_ON_STEP + OPERAND_STEPS - 1, OPERAND_STEPS, meta["operands"][8]["spikes_in_window"],
                meta["operands"][16]["min"] / 65536.0, meta["operands"][16]["max"] / 65536.0))
    with open(os.path.join(OUT, "RESULTS.md"), "w") as fh:
        fh.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
