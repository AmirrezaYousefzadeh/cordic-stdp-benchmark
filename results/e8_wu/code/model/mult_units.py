"""Bit-accurate integer models of the squaring units (specs/mult_units.md).

Every unit computes y = v^2 for a signed input code vc (value vc / 2^f, Q8.f, two's complement, 8 + f bits) and
returns an output code yc (value yc / 2^f, Q16.f, two's complement, 16 + f bits). All arithmetic is integer (numpy
int64); right shifts are arithmetic (floor) shifts. These models are the golden reference for the RTL of
rtl/gen_mult.py: the Verilog must match them bit for bit.

  M1 cordic_sq   linear-mode CORDIC of Heidarpur et al. 2019 (Fig. 1), iterations i = -k .. n_frac
  M2 seq_sq      sequential shift-and-add two's complement multiplier, one partial product per step
  M3 comb_sq     the exact product, truncated to f fraction bits

Self-test (specs/mult_units.md section 3; every input code for f = 8 and f = 16, Python integers as the oracle;
about two minutes on one core, under 1 GB):
    .venv/bin/python -I model/mult_units.py [--json results/rtl_mult/model_selftest.json] [--quick]
"""
import math

import numpy as np

INT_BITS_IN = 8      # integer bits of the input, sign included
INT_BITS_OUT = 16    # integer bits of the output, sign included
K_PAPER = 6          # the paper's k: the first step is 2^k = 64


def in_width(f):
    return INT_BITS_IN + f


def out_width(f):
    return INT_BITS_OUT + f


def _as_int(v):
    return np.asarray(v, dtype=np.int64)


def _out(y, shape):
    """Always an int64 ndarray of the input's shape (also for 0-d input)."""
    return np.asarray(y, dtype=np.int64).reshape(shape)


def _check(v, f):
    f = int(f)
    if not 1 <= f <= 22:
        raise ValueError("f = %d is outside 1 .. 22 (int64 arithmetic)" % f)
    lim = 1 << (f + INT_BITS_IN - 1)
    if v.size and (int(v.min()) < -lim or int(v.max()) >= lim):
        raise ValueError("input code outside the Q8.%d range [%d, %d)" % (f, -lim, lim))
    return f


def exact_sq(v, f):
    """E = floor(vc^2 / 2^f): the exact product truncated to f fraction bits (the reference of every unit)."""
    v = _as_int(v)
    f = _check(v, f)
    return _out(np.right_shift(v * v, f), v.shape)


def _cordic_check(f, n_frac, k, tie):
    n_frac, k = int(n_frac), int(k)
    if not 0 <= n_frac <= f:
        raise ValueError("n_frac = %d must be in 0 .. f = %d (the last step 2^-n must be a code)" % (n_frac, f))
    if k < 0:
        raise ValueError("k must be >= 0")
    if tie not in ("gt", "ge"):
        raise ValueError("tie must be 'gt' (the paper's x > 0) or 'ge' (the sign bit, x >= 0)")
    return n_frac, k


def cordic_sq(v, f, n_frac, k=K_PAPER, tie="gt"):
    """M1: y = x; z = 0; for i = -k .. n_frac: if x > 0 {x -= 2^-i; z += y 2^-i} else {x += 2^-i; z -= y 2^-i}.
    The term y 2^-i is a left shift for i <= 0 and a floor shift for i > 0. Returns z."""
    v = _as_int(v)
    f = _check(v, f)
    n_frac, k = _cordic_check(f, n_frac, k, tie)
    x = v.copy()
    z = np.zeros_like(v)
    for i in range(-k, n_frac + 1):
        s = np.int64(1) << (f - i)
        t = np.left_shift(v, -i) if i <= 0 else np.right_shift(v, i)
        pos = (x > 0) if tie == "gt" else (x >= 0)
        x = np.where(pos, x - s, x + s)
        z = np.where(pos, z + t, z - t)
    return _out(z, v.shape)


def cordic_sq_trace(v, f, n_frac, k=K_PAPER, tie="gt"):
    """M1 with its intermediate values, for the tests and for the RTL generator's width analysis. Returns a dict:
    z (result), x_final, pos (list: direction of each iteration, True = the x > 0 branch), and the ranges
    x_rng[j], z_rng[j] (value before iteration j, j = 0 .. iterations; the last entry is the final value) and
    t_rng[j] (the term of iteration j), each a (min, max) pair over the inputs given."""
    v = _as_int(v)
    f = _check(v, f)
    n_frac, k = _cordic_check(f, n_frac, k, tie)
    x = v.copy()
    z = np.zeros_like(v)
    rng = lambda a: (int(a.min()), int(a.max()))
    x_rng, z_rng, t_rng, pos_all = [rng(x)], [rng(z)], [], []
    for i in range(-k, n_frac + 1):
        s = np.int64(1) << (f - i)
        t = np.left_shift(v, -i) if i <= 0 else np.right_shift(v, i)
        pos = (x > 0) if tie == "gt" else (x >= 0)
        x = np.where(pos, x - s, x + s)
        z = np.where(pos, z + t, z - t)
        x_rng.append(rng(x))
        z_rng.append(rng(z))
        t_rng.append(rng(t))
        pos_all.append(pos)
    return dict(z=z, x_final=x, pos=pos_all, x_rng=x_rng, z_rng=z_rng, t_rng=t_rng)


def seq_sq_trace(v, f):
    """M2 with the ranges of its registers: returns (yc, P range, S range) over the inputs given."""
    v = _as_int(v)
    f = _check(v, f)
    W = in_width(f)
    A = v
    Q = v & ((1 << W) - 1)
    P = np.zeros_like(v)
    p_lo = p_hi = s_lo = s_hi = 0
    for j in range(W):
        q0 = Q & 1
        S = np.where(q0 == 1, P - A if j == W - 1 else P + A, P)
        Q = ((S & 1) << (W - 1)) | (Q >> 1)
        P = np.right_shift(S, 1)
        if v.size:
            s_lo, s_hi = min(s_lo, int(S.min())), max(s_hi, int(S.max()))
            p_lo, p_hi = min(p_lo, int(P.min())), max(p_hi, int(P.max()))
    prod = np.left_shift(P, W) + Q
    return _out(np.right_shift(prod, f), v.shape), (p_lo, p_hi), (s_lo, s_hi)


def seq_sq(v, f):
    """M2: sequential shift-and-add multiplier for two's complement operands, computing vc * vc one multiplier bit
    per step (least significant first; the last step subtracts). Returns the product truncated to f fraction bits."""
    return seq_sq_trace(v, f)[0]


def comb_sq(v, f):
    """M3: (vc * vc) >> f in one step."""
    return exact_sq(v, f)


def cordic_sq_float(x, n_frac, k=K_PAPER, tie="gt"):
    """Fig. 1 of the paper in float64, without any word length."""
    x = np.array(x, dtype=np.float64)
    y = x.copy()
    z = np.zeros_like(x)
    for i in range(-int(k), int(n_frac) + 1):
        s = 2.0 ** (-i)
        pos = (x > 0) if tie == "gt" else (x >= 0)
        x = np.where(pos, x - s, x + s)
        z = np.where(pos, z + y * s, z - y * s)
    return z


# ---- the same units on bus codes (two's complement bit patterns), in the calling convention of the exponential
# ---- units, fn(n, c, fo, **params); c is ignored

def from_bus(n, width):
    n = _as_int(n)
    return np.where(n >= (1 << (width - 1)), n - (1 << width), n)


def to_bus(code, width):
    return _as_int(code) & ((1 << width) - 1)


def cordic_sq_bus(n, c, fo, n_frac, k=K_PAPER, tie="gt"):
    return to_bus(cordic_sq(from_bus(n, in_width(fo)), fo, n_frac, k, tie), out_width(fo))


def seq_sq_bus(n, c, fo):
    return to_bus(seq_sq(from_bus(n, in_width(fo)), fo), out_width(fo))


def comb_sq_bus(n, c, fo):
    return to_bus(comb_sq(from_bus(n, in_width(fo)), fo), out_width(fo))


def all_codes(f, chunk=1 << 20):
    """Every input code of Q8.f in ascending order, in int64 chunks."""
    lim = 1 << (f + INT_BITS_IN - 1)
    for lo in range(-lim, lim, chunk):
        yield np.arange(lo, min(lo + chunk, lim), dtype=np.int64)


def square_nrmsd_float(n_frac, lo=-100.0, hi=100.0, step=0.01, tie="gt"):
    """NRMSD of the float CORDIC square against x^2 on lo, lo + step, .., hi, as the paper computes it for its
    Fig. 2: RMS(z - x^2) / (max x^2 - min x^2)."""
    m = int(round((hi - lo) / step))
    x = lo + step * np.arange(m + 1)
    ref = x * x
    return float(np.sqrt(np.mean((cordic_sq_float(x, n_frac, tie=tie) - ref) ** 2)) / (ref.max() - ref.min()))


# ----------------------------------------------------------------------------------------------------------------
# self-test (specs/mult_units.md section 3)
# ----------------------------------------------------------------------------------------------------------------

PAPER_FIG2_NRMSD = 5.2177e-5          # the paper, p. 2653
NEURON_RANGE = (-100.0, 30.0)         # the membrane potential range the paper names (p. 2652)
SELFTEST_M1 = {8: (5, 6, 8), 16: (6, 8, 10, 12, 16)}


def _selftest_exact(f, codes, fails):
    """Property 1: M2 = M3 = E on every code, E from Python integers."""
    n = 0
    for v in codes:
        oracle = np.array([(c * c) >> f for c in v.tolist()], dtype=np.int64)
        y2, p_rng, s_rng = seq_sq_trace(v, f)
        y3 = comb_sq(v, f)
        W = in_width(f)
        if not np.array_equal(exact_sq(v, f), oracle):
            fails.append("f=%d: exact_sq differs from the Python-integer oracle" % f)
        if not np.array_equal(y2, oracle):
            fails.append("f=%d: M2 differs from the exact product" % f)
        if not np.array_equal(y3, oracle):
            fails.append("f=%d: M3 differs from the exact product" % f)
        if not (-(1 << (W - 1)) <= p_rng[0] and p_rng[1] < (1 << (W - 1))):
            fails.append("f=%d: M2 register P leaves %d bits: %s" % (f, W, p_rng))
        if not (-(1 << W) <= s_rng[0] and s_rng[1] < (1 << W)):
            fails.append("f=%d: M2 sum S leaves %d bits: %s" % (f, W + 1, s_rng))
        if int(oracle.min()) < 0 or int(oracle.max()) > (1 << (f + 14)):
            fails.append("f=%d: E outside [0, 2^(f+14)]" % f)
        if not (np.array_equal(seq_sq_bus(to_bus(v, W), None, f), to_bus(oracle, out_width(f)))
                and np.array_equal(comb_sq_bus(to_bus(v, W), None, f), to_bus(oracle, out_width(f)))):
            fails.append("f=%d: bus wrappers of M2/M3 differ" % f)
        n += v.size
    return n


def _selftest_cordic(f, n_frac, tie, codes, fails):
    """Properties 2-4 of M1 on every code; returns the error statistics."""
    W, WO, k = in_width(f), out_width(f), K_PAPER
    S = float(1 << f)
    tag = "f=%d n=%d tie=%s" % (f, n_frac, tie)
    cnt = 0
    amax, amax_v, esum, esq, ymin, ymax = -1, 0, 0, 0, 0, 0
    r_cnt, r_amax, r_sum, r_sq = 0, 0, 0, 0
    xf_lo = xf_hi = 0
    for v in codes:
        tr = cordic_sq_trace(v, f, n_frac, k, tie)
        z = tr["z"]
        if not np.array_equal(z, cordic_sq(v, f, n_frac, k, tie)):
            fails.append(tag + ": cordic_sq_trace differs from cordic_sq")
        oracle = np.array([(c * c) >> f for c in v.tolist()], dtype=np.int64)
        err = z - oracle
        a = np.abs(err)
        # property 2: |err| < |vc| 2^-n + n + 1, in integers: (|err| - n - 1) 2^n < |vc|
        if np.any(np.left_shift(a - n_frac - 1, n_frac) >= np.abs(v)):
            fails.append(tag + ": error bound |err| < |vc| 2^-n + n + 1 violated")
        # property 3: ranges
        if int(z.min()) < -n_frac or int(z.max()) >= (1 << (WO - 1)):
            fails.append(tag + ": result outside [-n, 2^(f+15))")
        if any(lo < -(1 << (W - 1)) or hi >= (1 << (W - 1)) for lo, hi in tr["x_rng"]):
            fails.append(tag + ": x leaves %d bits" % W)
        if any(lo < -(1 << (WO - 1)) or hi >= (1 << (WO - 1)) for lo, hi in tr["z_rng"]):
            fails.append(tag + ": z leaves %d bits" % WO)
        if any(lo < -(1 << (W + k - 1)) or hi >= (1 << (W + k - 1)) for lo, hi in tr["t_rng"]):
            fails.append(tag + ": a term leaves %d bits" % (W + k))
        if int(np.abs(tr["x_final"]).max()) > (1 << (f - n_frac)):
            fails.append(tag + ": |x_final| > 2^-n")
        # property 4: the directions are the bits of (vc - 1) (gt) or vc (ge) in offset binary
        off = (v - 1 if tie == "gt" else v) + (1 << (f + INT_BITS_IN - 1))
        keep = np.ones(v.shape, dtype=bool) if tie == "ge" else (v != -(1 << (W - 1)))
        zsum = np.zeros_like(v)
        for j, i in enumerate(range(-k, n_frac + 1)):
            bit = (np.right_shift(off, f + 1 - i) & 1) == 1
            if not np.array_equal(bit[keep], tr["pos"][j][keep]):
                fails.append(tag + ": direction of iteration i=%d is not bit %d of the offset-binary input"
                             % (i, f + 1 - i))
                break
            t = np.left_shift(v, -i) if i <= 0 else np.right_shift(v, i)
            zsum = zsum + np.where(tr["pos"][j], t, -t)
        if not np.array_equal(zsum, z):
            fails.append(tag + ": z is not the sum of the signed terms")
        if not np.array_equal(cordic_sq_bus(to_bus(v, W), None, f, n_frac, k, tie), to_bus(z, WO)):
            fails.append(tag + ": bus wrapper differs")
        # statistics
        j = int(a.argmax())
        if int(a[j]) > amax:
            amax, amax_v = int(a[j]), int(v[j])
        esum += int(err.sum())
        esq += int((err * err).sum())
        cnt += v.size
        ymin, ymax = min(ymin, int(z.min())), max(ymax, int(z.max()))
        xf_lo, xf_hi = min(xf_lo, int(tr["x_final"].min())), max(xf_hi, int(tr["x_final"].max()))
        m = (v >= int(NEURON_RANGE[0] * S)) & (v <= int(NEURON_RANGE[1] * S))
        if m.any():
            r_cnt += int(m.sum())
            r_amax = max(r_amax, int(a[m].max()))
            r_sum += int(err[m].sum())
            r_sq += int((err[m] * err[m]).sum())
    return dict(f=f, n_frac=n_frac, tie=tie, iterations=k + n_frac + 1, codes=cnt,
                max_abs_lsb=amax, max_abs=amax / S, max_abs_at=amax_v / S, mean_lsb=esum / cnt,
                rms_lsb=math.sqrt(esq / cnt), y_min=ymin, y_max=ymax, x_final_min=xf_lo, x_final_max=xf_hi,
                bound_at_full_scale_lsb=(1 << (W - 1 - n_frac)) + n_frac + 1,
                neuron_range=list(NEURON_RANGE), neuron_max_abs=r_amax / S, neuron_mean=r_sum / r_cnt / S,
                neuron_rms=math.sqrt(r_sq / r_cnt) / S,
                neuron_nrmsd=math.sqrt(r_sq / r_cnt) / S / (NEURON_RANGE[0] ** 2))


def selftest(quick=False, verbose=True):
    """Runs every property of the spec. quick: f = 16 on every 61st code only. Returns (passed, summary dict)."""
    fails, m1, exact = [], [], []
    for f in (8, 16):
        def codes():
            for v in all_codes(f):
                yield v[::61] if (quick and f == 16) else v
        n = _selftest_exact(f, codes(), fails)
        exact.append(dict(f=f, codes=n, exhaustive=not (quick and f == 16)))
        if verbose:
            print("f=%2d: M2 = M3 = exact product on %d codes%s" % (f, n, "" if not fails else "  FAIL"))
        for n_frac in SELFTEST_M1[f]:
            for tie in ("gt", "ge"):
                r = _selftest_cordic(f, n_frac, tie, codes(), fails)
                m1.append(r)
                if verbose:
                    print("f=%2d: M1 n=%2d tie=%s (%d iterations): max |err| = %d LSB = %.4f at v = %.4f, mean %.3f "
                          "LSB, rms %.1f LSB; y in [%d, %d]; x_final in [%d, %d] LSB; on %g <= v <= %g: max %.4f, "
                          "mean %+.5f, rms %.5f" % (
                              f, n_frac, tie, r["iterations"], r["max_abs_lsb"], r["max_abs"], r["max_abs_at"],
                              r["mean_lsb"], r["rms_lsb"], r["y_min"], r["y_max"], r["x_final_min"],
                              r["x_final_max"], NEURON_RANGE[0], NEURON_RANGE[1], r["neuron_max_abs"],
                              r["neuron_mean"], r["neuron_rms"]))
    # property 5: the paper's NRMSD of the square function (Fig. 2)
    fig2 = {n: square_nrmsd_float(n) for n in (5, 6, 8, 10, 12)}
    fig2_ge = square_nrmsd_float(6, tie="ge")
    if abs(fig2[6] - PAPER_FIG2_NRMSD) > 5e-10:
        fails.append("float CORDIC square, n = 6: NRMSD %.5e, the paper gives %.4e" % (fig2[6], PAPER_FIG2_NRMSD))
    if verbose:
        print("float CORDIC square on x = -100:0.01:100, NRMSD: " + ", ".join(
            "n=%d: %.4e" % kv for kv in sorted(fig2.items())) + " (paper, Fig. 2: %.4e; 'ge' at n=6: %.4e)"
            % (PAPER_FIG2_NRMSD, fig2_ge))
    # argument checks
    for bad in (lambda: cordic_sq([0], 8, 9), lambda: cordic_sq([1 << 15], 8, 6), lambda: seq_sq([-(1 << 15) - 1], 8),
                lambda: cordic_sq([0], 8, 6, tie="x")):
        try:
            bad()
            fails.append("an invalid argument was accepted")
        except ValueError:
            pass
    for fn in (lambda v: cordic_sq(v, 8, 6), lambda v: seq_sq(v, 8), lambda v: comb_sq(v, 8)):
        if fn(np.zeros((2, 3), dtype=np.int64)).shape != (2, 3) or fn(np.int64(5)).shape != () \
                or fn(np.zeros(0, dtype=np.int64)).size != 0:
            fails.append("shape of the result differs from the shape of the input")
    summary = dict(passed=not fails, failures=fails, quick=bool(quick), exact=exact, m1=m1,
                   fig2_nrmsd={str(k): v for k, v in fig2.items()}, fig2_nrmsd_ge_n6=fig2_ge,
                   paper_fig2_nrmsd=PAPER_FIG2_NRMSD)
    if verbose:
        for s in fails:
            print("FAIL:", s)
        print("SELFTEST %s" % ("PASS" if not fails else "FAIL (%d)" % len(fails)))
    return not fails, summary


if __name__ == "__main__":
    import hashlib
    import json
    import sys

    args = sys.argv[1:]
    ok, summ = selftest(quick="--quick" in args)
    if "--json" in args:
        path = args[args.index("--json") + 1]
        with open(__file__, "rb") as fh:
            summ["model_sha256"] = hashlib.sha256(fh.read()).hexdigest()
        with open(path, "w") as fh:
            json.dump(summ, fh, indent=1)
    sys.exit(0 if ok else 1)
