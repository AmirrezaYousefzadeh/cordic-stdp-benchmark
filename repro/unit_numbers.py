"""Reproduction of unit-level numbers that the surveyed learning papers publish about their exponential units.
For each number: the published value (with its conditions, from survey/works/*.json), and our value with the
algorithm as printed and with stated alternative readings. Writes results/repro/REPRO.md and repro.json.
Light: about a minute on one core.

Sources (PDF pages in survey/works/<key>.json):
  Wu et al., TCAS-I 2021: Algorithms 1-2, Table I, Fig. 7.     Heidarpur et al., TCAS-I 2019: Fig. 9, Fig. 10.
  Bahrami and Nazari, Sci. Rep. 2024: Algorithm 1, Table 1, Table 7.     Sheng et al., APCCAS 2024: Table II.
"""
import json
import math
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from model import exp_units as U  # noqa: E402

THETAS = [k / 100 for k in range(-100, 101)]          # Wu: 201 inputs from -1 to 1 in steps of 0.01
REPEATS = (4, 13, 40)


# ---------------------------------------------------------------------------------------------------------------
# Conventional hyperbolic CORDIC for e^theta, two registers (x, y), as Wu's Algorithm 1
# ---------------------------------------------------------------------------------------------------------------
def conv_indices(n, repeats):
    out, i = [], 1
    while len(out) < n:
        out.append(i)
        if repeats and i in REPEATS and len(out) < n:
            out.append(i)
        i += 1
    return out


def conv_cordic_exp(theta, n, repeats, frac_bits=None):
    """n iterations. frac_bits=None: double precision; otherwise x, y, z are integers with frac_bits fraction bits,
    the shifted terms are truncated (floor) and the constants rounded."""
    idx = conv_indices(n, repeats)
    K = 1.0
    for i in idx:
        K *= math.sqrt(1.0 - 2.0 ** (-2 * i))
    if frac_bits is None:
        x, y, z = 1.0 / K, 0.0, theta
        for i in idx:
            d = 1.0 if z > 0 else -1.0
            x, y = x + d * y * 2.0 ** -i, y + d * x * 2.0 ** -i
            z -= d * math.atanh(2.0 ** -i)
        return x + y
    S = 1 << frac_bits
    x, y, z = int(round(S / K)), 0, int(round(theta * S))
    for i in idx:
        a = int(round(math.atanh(2.0 ** -i) * S))
        if z > 0:
            x, y, z = x + (y >> i), y + (x >> i), z - a
        else:
            x, y, z = x - (y >> i), y - (x >> i), z + a
    return (x + y) / S


# ---------------------------------------------------------------------------------------------------------------
# Angle recoding (Wu's Algorithm 2 with the selected index used for the shift, the angle and the scale factor)
# ---------------------------------------------------------------------------------------------------------------
def recode_exp_float(theta, nbits, rule):
    A = [math.atanh(2.0 ** -i) for i in range(1, nbits + 1)]
    z, y, it = theta, 1.0, 0
    while abs(z) >= 2.0 ** -nbits and it < 4 * nbits:
        a = abs(z)
        if rule == "nearest":
            j = min(range(len(A)), key=lambda q: abs(A[q] - a))
        else:                                   # the largest angle that does not exceed the remaining angle
            c = [q for q in range(len(A)) if A[q] <= a]
            j = c[0] if c else len(A) - 1
        d = 1.0 if z >= 0 else -1.0
        y *= math.exp(d * A[j])
        z -= d * A[j]
        it += 1
    return y, it


def recode_exp_fixed(theta, nbits, rule):
    """The same in fixed point with nbits fraction bits: Y and z integers, constants rounded, products truncated."""
    S = 1 << nbits
    A = [int(round(math.atanh(2.0 ** -i) * S)) for i in range(1, nbits + 1)]
    Ep = [int(round(math.exp(math.atanh(2.0 ** -i)) * S)) for i in range(1, nbits + 1)]
    Em = [int(round(math.exp(-math.atanh(2.0 ** -i)) * S)) for i in range(1, nbits + 1)]
    z, y, it = int(round(theta * S)), S, 0
    while abs(z) >= 1 and it < 4 * nbits:
        a = abs(z)
        if rule == "nearest":
            j = min(range(len(A)), key=lambda q: abs(A[q] - a))
        else:
            c = [q for q in range(len(A)) if A[q] <= a]
            j = c[0] if c else len(A) - 1
        if z >= 0:
            y, z = (y * Ep[j]) >> nbits, z - A[j]
        else:
            y, z = (y * Em[j]) >> nbits, z + A[j]
        it += 1
    return y / S, it


def wu():
    rows = []
    pub_it = {6: 2.27, 8: 4.18, 16: 7.88, 24: 10.48}
    for nb, pub in pub_it.items():
        near = np.mean([recode_exp_float(t, nb, "nearest")[1] for t in THETAS])
        noov = np.mean([recode_exp_float(t, nb, "noovershoot")[1] for t in THETAS])
        rows.append(dict(paper="Wu 2021", quantity=f"average iterations of the fast CORDIC, {nb} bit (Table I)",
                         published=pub, ours={"nearest angle": round(float(near), 2),
                                              "largest angle not exceeding": round(float(noov), 2)}))
    pub_err = {4: (1.97e-1, 7.08e-2), 6: (5.23e-2, 4.21e-2), 8: (1.74e-2, 1.05e-2), 16: (9.04e-5, 8.51e-5),
               24: (5.08e-7, 4.42e-7)}
    ex = [math.exp(t) for t in THETAS]
    for nb, (pc, pf) in pub_err.items():
        o = {}
        for lab, rep, fb in (("as printed, double precision", False, None),
                             ("with repeated iterations, double precision", True, None),
                             ("as printed, n fraction bits", False, nb),
                             ("with repeated iterations, n fraction bits", True, nb)):
            o[lab] = float(np.mean([abs(conv_cordic_exp(t, nb, rep, fb) - e) for t, e in zip(THETAS, ex)]))
        rows.append(dict(paper="Wu 2021", quantity=f"average absolute error, conventional CORDIC, {nb} bit (Fig. 7)",
                         published=pc, ours=o))
        o = {}
        for rule in ("nearest", "noovershoot"):
            o[f"double precision, {rule}"] = float(np.mean([abs(recode_exp_float(t, nb, rule)[0] - e)
                                                            for t, e in zip(THETAS, ex)]))
            o[f"n fraction bits, {rule}"] = float(np.mean([abs(recode_exp_fixed(t, nb, rule)[0] - e)
                                                           for t, e in zip(THETAS, ex)]))
        rows.append(dict(paper="Wu 2021", quantity=f"average absolute error, fast CORDIC, {nb} bit (Fig. 7)",
                         published=pf, ours=o))
    return rows


# ---------------------------------------------------------------------------------------------------------------
# Heidarpur 2019, Fig. 9: product of stored constants selected by the bits of the fraction of x, x in [-1, 0]
# ---------------------------------------------------------------------------------------------------------------
def heidarpur_exp(x, n):
    """e^x for x in [-1, 0]: the magnitude u = -x is scanned bit by bit (n bits), constants e^(-2^-i)."""
    u, p, f = -x, 0.5, 1.0
    for i in range(1, n + 1):
        if p <= u:
            u -= p
            f *= math.exp(-p)
        p /= 2
    return f


def heidarpur():
    xs = np.linspace(-1.0, 0.0, 20001)
    ex = np.exp(xs)
    rows = []
    o = {}
    for n in (6, 8):
        y = np.array([heidarpur_exp(float(x), n) for x in xs])
        o[f"{n} constants, exact constants, double precision"] = float(
            np.sqrt(np.mean((y - ex) ** 2)) / (ex.max() - ex.min()))
    # our unit C3 with 8 input fraction bits and 8 output bits, compared at its own input grid
    n = np.arange(257)
    for t in (2, 3, None):
        y = U.bitprod_exp(n, 2.0 ** -8, 8, guard=3, csd_terms=t) / 256.0
        ref = np.exp(-n / 256.0)
        o[f"our unit, input on the 8-bit grid, {'full' if t is None else str(t) + '-term'} constants, 8 output bits"] = \
            float(np.sqrt(np.mean((y - ref) ** 2)) / (ref.max() - ref.min()))
    rows.append(dict(paper="Heidarpur 2019", quantity="NRMSD of the exponential, n = 8, x from -1 to 0 (Fig. 10)",
                     published=2.38e-3, ours=o))
    return rows


# ---------------------------------------------------------------------------------------------------------------
# Bahrami and Nazari 2024, Algorithm 1 (Exp) in double precision, and their hardware setting with our unit
# ---------------------------------------------------------------------------------------------------------------
def bahrami_exp(x, n_exp, int_mode):
    xi = math.floor(x) if int_mode == "floor" else int(x)
    z = x - xi
    p, f = 0.5, 1.0
    for i in range(1, n_exp + 1):
        if p < z:
            z -= p
            f *= math.exp(2.0 ** -i)
        p /= 2
    f *= 1 + z * (1 + z / 2 * (1 + z / 3 * (1 + z / 4)))
    return f * math.exp(xi)          # |x_int| multiplications or divisions by e


def bahrami():
    rng = np.random.default_rng(1)
    xs = rng.uniform(-700.0, 700.0, 200000)
    rows = []
    pub = {2: 1.14e-6, 4: 1.26e-9, 8: 2e-14}
    for n_exp, p in pub.items():
        o = {}
        for mode in ("floor", "truncate"):
            y = np.array([bahrami_exp(float(x), n_exp, mode) for x in xs[:50000]])
            ex = np.exp(xs[:50000])
            o[f"double precision, int() = {mode}"] = float(np.mean(np.abs((ex - y) / ex)))
        rows.append(dict(paper="Bahrami 2024", published=p, ours=o,
                         quantity=f"mean relative error of the Exp algorithm, n = {n_exp} (Table 1)"))
    # hardware: 4 constants, first-order tail, input 3 + 8 bits in (-7, 0), output 8 fraction bits
    n = np.arange(1, 7 * 256)
    ref = np.exp(-n / 256.0)
    o = {}
    for g in (0, 1, 3):
        y = U.bitprod_exp(n, 2.0 ** -8, 8, guard=g, tail_bits=4) / 256.0
        o[f"our unit with a 4-bit tail, guard {g}"] = float(np.mean(np.abs((ref - y) / ref)))
    for fb in (8, 12, 16):
        y = np.floor(ref * (1 << fb) + 0.5) / (1 << fb)
        o[f"exactly rounded output with {fb} fraction bits (lower bound for that format)"] = float(
            np.mean(np.abs((ref - y) / ref)))
    rows.append(dict(paper="Bahrami 2024", published=5.67e-3, ours=o,
                     quantity="mean relative error of the Exp hardware, 4 iterations, 3 + 8 bits (Table 7)"))
    return rows


def sheng():
    ex = [math.exp(t) for t in THETAS]
    o = {}
    for n in (8, 12, 16):
        o[f"conventional, {n} iterations with repeats, double precision, inputs -1..1"] = float(
            np.mean([abs(conv_cordic_exp(t, n, True) - e) for t, e in zip(THETAS, ex)]))
    o["conventional, 16 iterations with repeats, 16 fraction bits, inputs -1..1"] = float(
        np.mean([abs(conv_cordic_exp(t, 16, True, 16) - e) for t, e in zip(THETAS, ex)]))
    return [dict(paper="Sheng 2024", published="9.043e-5 (conventional, 12 iterations), 5.502e-5 (proposed, 8)",
                 quantity="average absolute error, (8,16)-bit format; inputs not stated (Table II)", ours=o)]


def fmt(v):
    if isinstance(v, str):
        return v
    return f"{v:.3g}"


def main():
    rows = wu() + heidarpur() + bahrami() + sheng()
    out = os.path.join(ROOT, "results", "repro")
    os.makedirs(out, exist_ok=True)
    json.dump(rows, open(os.path.join(out, "repro.json"), "w"), indent=1)
    with open(os.path.join(out, "REPRO.md"), "w") as f:
        f.write("# Published unit-level numbers and our re-computation (repro/unit_numbers.py)\n\n"
                "| paper | quantity | published | ours |\n|---|---|---|---|\n")
        for r in rows:
            ours = "; ".join(f"{k}: {fmt(v)}" for k, v in r["ours"].items())
            f.write(f"| {r['paper']} | {r['quantity']} | {fmt(r['published'])} | {ours} |\n")
    print(open(os.path.join(out, "REPRO.md")).read())


if __name__ == "__main__":
    main()
