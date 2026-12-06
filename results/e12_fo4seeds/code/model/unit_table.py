"""Unit-level table of the paper: for every role, precision and method, the unit setting used and its error against
the exact value over the role's input domain (model/sizing.py). Writes results/units/units.csv and UNITS.md.
Light: a few seconds on one core.

Columns: max |error| against the exactly rounded value (output LSBs); bias = mean signed error against the real
value; bias_2tau = the same over the inputs with n c <= 2; rms error; "work" = what the unit has to do per
evaluation (table entries, iterations, constants, average steps).
"""
import csv
import math
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from model import exp_units as U  # noqa: E402
from model import sizing as Z  # noqa: E402

PLAN = {"r1": (2, 3, 4, 6, 8, 10, 12), "r2": (2, 4, 6, 8), "r3": (8, 12)}


def row(role, fo, method, setting, y, n, c, work):
    d = U.error_stats(y, U.ref_exp(n, c, fo))
    b = U.bias_stats(y, n, c, fo)
    return dict(role=role, fo=fo, method=method, setting=setting, max_err=d["max_abs"],
                bias=round(b["bias"], 4), bias_2tau=round(b["bias_2tau"], 4), rms=round(b["rms"], 4), work=work)


def main():
    rows = []
    for role, fos in PLAN.items():
        for fo in fos:
            c, n = Z.role_c(role, fo), Z.domain(role, fo)
            nb = int(n.max()).bit_length()
            rows.append(row(role, fo, "B1 table", "", U.lut_exp(n, c, fo), n, c, fo and
                            f"{Z.lut_entries(role, fo)} non-zero entries x {fo + 1} bit; input {nb} bit"))
            k = Z.min_cordic(role, fo)
            rows.append(row(role, fo, "C1 CORDIC (smallest)", Z.spec("cordic", k),
                            U.cordic_exp(n, c, fo, **k), n, c, f"{k['iters']} iterations, W = {fo + k['guard']}"))
            rows.append(row(role, fo, "C1 CORDIC (default)", "cordic:guard=3",
                            U.cordic_exp(n, c, fo), n, c, f"{fo + 4} iterations, W = {fo + 3}"))
            k = Z.min_recode(role, fo)
            y, it = U.recode_exp(n, c, fo, return_iters=True, **k)
            rows.append(row(role, fo, "C2 recoding CORDIC (smallest)", Z.spec("recode", k), y, n, c,
                            f"{it.mean():.2f} steps on average, {int(it.max())} at most, W = {fo + k['guard']}"))
            k = Z.min_bitprod(role, fo)
            rows.append(row(role, fo, "C3 constants, full", Z.spec("bitprod", k),
                            U.bitprod_exp(n, c, fo, **k), n, c, f"{nb} constants, W = {fo + k['guard']}"))
            kt = Z.min_bitprod_terms(role, fo)
            if kt:
                rows.append(row(role, fo, "C3 constants, fewest terms", Z.spec("bitprod", kt),
                                U.bitprod_exp(n, c, fo, **kt), n, c,
                                f"{nb} constants of {kt['csd_terms']} terms, W = {fo + kt['guard']}"))
            for t in (2, 3):
                kk = dict(Z.min_bitprod(role, fo), csd_terms=t)
                rows.append(row(role, fo, f"C3 constants, {t} terms", Z.spec("bitprod", kk),
                                U.bitprod_exp(n, c, fo, **kk), n, c, f"{nb} constants of {t} terms"))
            if role == "r3":
                kk = Z.min_bitprod(role, fo, tail_bits=fo // 2)
                rows.append(row(role, fo, "C3 constants + linear tail", Z.spec("bitprod", kk),
                                U.bitprod_exp(n, c, fo, **kk), n, c,
                                f"{nb - fo // 2} constants and one {fo // 2}-bit tail, W = {fo + kk['guard']}"))
            if role == "r1":
                k = Z.min_pow2(role, fo)
                rows.append(row(role, fo, "B4 base-2 with table", Z.spec("pow2", k),
                                U.pow2_exp(n, c, fo, **k), n, c,
                                f"{2 ** k['frac_bits']} entries, W = {fo + k['guard']}"))
                rows.append(row(role, fo, "2^x substitution", "pow2sub",
                                np.floor(2.0 ** (-n * c) * (1 << fo) + 0.5).astype(np.int64), n, c,
                                "another function: time constant longer by 1/ln 2"))
        # the shift-decay trace is not an exponential unit: compare it with its own decay (1 - 2^-k)^t
    for k_, g in ((5, 5),):
        for fo in (4, 8, 12):
            c = U.shift_decay_c_eff(k_)          # its own rate: (1 - 2^-k) per step, time constant 2^k - 1/2 steps
            n = Z.domain("r1", fo)
            for rnd in ("floor", "round", "ceil"):
                y = U.shift_decay_trace(k_, int(n.max()), fo, guard=g, rounding=rnd)
                rows.append(row("r1", fo, f"B2 shift decay ({rnd})", f"k={k_}, guard={g}", y, n, c,
                                f"one subtraction per time step, register {fo + g} fraction bits"))
    out = os.path.join(ROOT, "results", "units")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "units.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(out, "UNITS.md"), "w") as f:
        f.write("# Unit settings and errors per role (model/unit_table.py)\n\n"
                "Errors in output LSBs over the role's input domain (model/sizing.py). max = against the exactly "
                "rounded value; bias = mean signed error against the real value; bias 2 tau = the same over "
                "n c <= 2. The shift-decay trace is compared with its own decay (1 - 2^-k)^t (time constant 31.5 steps "
                "for k = 5).\n\n")
        for role in PLAN:
            f.write(f"## {role}: {Z.ROLES[role]['text']}\n\n| Fo | method | setting | max | bias | bias 2 tau | rms | "
                    "work per evaluation |\n|---|---|---|---|---|---|---|---|\n")
            for r in rows:
                if r["role"] == role:
                    f.write(f"| {r['fo']} | {r['method']} | {r['setting']} | {r['max_err']} | {r['bias']:+.3f} | "
                            f"{r['bias_2tau']:+.3f} | {r['rms']:.3f} | {r['work']} |\n")
            f.write("\n")
    print(f"{len(rows)} rows written to results/units/units.csv and UNITS.md")


if __name__ == "__main__":
    main()
