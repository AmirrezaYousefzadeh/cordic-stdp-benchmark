"""Bit-accurate integer models of the exponential units: batch 1 (specs/exp_units.md) and batch 2, the methods of
the surveyed papers (specs/exp_units_batch2.md).

Every function computes y = e^(-n*c) for an integer input code n, with an output code y in [0, 2^fo] (value y/2^fo).
All arithmetic after the constants are formed is integer (numpy int64); right shifts are floor shifts unless the spec
says "round". These models are the golden reference for the RTL: the Verilog must match them bit for bit.
"""
import math

import numpy as np

_REPEATS = (4, 13, 40)


def _as_int(n):
    return np.asarray(n, dtype=np.int64)


def _rnd(v):
    """round(v) of a constant as the spec defines it: floor(v + 1/2), half up."""
    return int(math.floor(v + 0.5))


def _round_shift(Y, sh):
    """(Y + 2^(sh-1)) >> sh elementwise; sh may be an array; sh == 0 means no shift and no rounding."""
    Y = np.asarray(Y, dtype=np.int64)
    sh = np.broadcast_to(np.asarray(sh, dtype=np.int64), Y.shape)
    half = np.where(sh > 0, np.left_shift(np.int64(1), np.maximum(sh - 1, 0)), 0)
    return np.right_shift(Y + half, sh)


def _clamp(y, fo):
    return np.clip(y, 0, 1 << fo).astype(np.int64)


def _out(y, shape):
    """Always an int64 ndarray of the input's shape (also for 0-d input)."""
    return np.asarray(y, dtype=np.int64).reshape(shape)


def ref_exp(n, c, fo):
    """floor(2^fo * e^(-n c) + 1/2) in float64."""
    n = _as_int(n)
    return _out(np.floor(np.exp(-n.astype(np.float64) * c) * float(1 << fo) + 0.5), n.shape)


def lut_exp(n, c, fo):
    """B1: a table of ref values indexed by n."""
    n = _as_int(n)
    if n.size == 0:
        return n.copy()
    table = ref_exp(np.arange(int(n.max()) + 1), c, fo)
    return _out(table[n], n.shape)


def cordic_indices(m):
    """First m iteration indices of hyperbolic CORDIC: 1, 2, 3, 4, 4, 5, ..., 13, 13, ..., 40, 40, ..."""
    out = []
    i = 1
    while len(out) < m:
        out.append(i)
        if i in _REPEATS and len(out) < m:
            out.append(i)
        i += 1
    return out


def cordic_constants(c, fo, guard=3, iters=None, const_frac=16):
    W = fo + guard
    m = fo + guard + 1 if iters is None else iters
    idx = cordic_indices(m)
    G = 1.0
    for i in idx:
        G *= math.sqrt(1.0 - 2.0 ** (-2 * i))
    return {
        "W": W, "m": m, "idx": idx,
        "P": const_frac, "C": _rnd(c * 2 ** (W + const_frac)), "L": _rnd(math.log(2.0) * 2 ** W),
        "Y0": _rnd(2 ** W / G), "A": [_rnd(math.atanh(2.0 ** -i) * 2 ** W) for i in idx],
    }


def cordic_exp(n, c, fo, guard=3, iters=None, const_frac=16):
    """C1: hyperbolic CORDIC in rotation mode, one datapath (x = y), with range reduction by ln 2."""
    n = _as_int(n)
    k = cordic_constants(c, fo, guard, iters, const_frac)
    Z = _round_shift(n * k["C"], const_frac)
    q = Z // k["L"]
    r = Z - q * k["L"]
    Y = np.full(n.shape, k["Y0"], dtype=np.int64)
    z = -r
    for i, a in zip(k["idx"], k["A"]):
        d = np.where(z >= 0, 1, -1).astype(np.int64)
        Y = Y + d * np.right_shift(Y, i)
        z = z - d * a
    under = q > fo + 1
    sh = np.where(under, 0, q + guard)
    y = _round_shift(Y, sh)
    y = np.where(under, 0, y)
    return _out(_clamp(y, fo), n.shape)


def spt_approx(v, t):
    """The integer v approximated by at most t signed powers of two, chosen greedily: at each step the power of
    two nearest to the remaining difference (a tie between two powers goes to the larger one). t=None: v itself.
    This is how a constant is realised by a short shift-and-add network. Returns a Python int."""
    if t is None:
        return int(v)
    v = int(v)
    acc = 0
    for _ in range(int(t)):
        r = v - acc
        if r == 0:
            break
        a = abs(r)
        p = a.bit_length() - 1                    # 2^p <= a < 2^(p+1)
        e = p + 1 if 2 * a >= 3 * (1 << p) else p  # nearest power of two; a = 1.5 * 2^p goes up
        acc += (1 << e) if r > 0 else -(1 << e)
    return acc


def bitprod_constants(c, fo, guard, b, csd_terms=None):
    W = fo + guard
    return [spt_approx(_rnd(math.exp(-(2.0 ** kk) * c) * 2 ** W), csd_terms) for kk in range(b)]


def bitprod_exp(n, c, fo, guard=3, csd_terms=None, tail_bits=0, const_frac=16):
    """B3 / C3, product of constants selected by the bits of n: Y = 2^W, then Y = (Y*K_k) >> W for every set bit
    k >= tail_bits of n (LSB first), K_k = round(e^(-2^k c) 2^W).
    csd_terms = t: every K_k is replaced by its greedy t-term signed power-of-two approximation (shift-and-add
    constants, as in Heidarpur et al. 2019). tail_bits = b: the lowest b bits of n are not given constants; their
    value z = (n mod 2^b) c is applied last as the first-order factor (1 - z) (Bahrami and Nazari 2024)."""
    n = _as_int(n)
    if n.size == 0:
        return n.copy()
    W = fo + guard
    b = max(1, int(n.max()).bit_length())
    K = bitprod_constants(c, fo, guard, b, csd_terms)
    Y = np.full(n.shape, 1 << W, dtype=np.int64)
    for kk in range(tail_bits, b):
        bit = np.right_shift(n, kk) & 1
        Y = np.where(bit == 1, np.right_shift(Y * K[kk], W), Y)
    if tail_bits > 0:
        Ct = _rnd(c * 2 ** (W + const_frac))
        T = _round_shift((n & ((1 << tail_bits) - 1)) * Ct, const_frac)      # z with W fraction bits
        Y = Y - np.right_shift(Y * T, W)
    return _out(_clamp(_round_shift(Y, guard), fo), n.shape)


def recode_constants(fo, guard=3):
    """C2 constants for indices i = 1..W: the angles A_i = round(atanh(2^-i) 2^W) and the merged step factors
    E+_i = round(e^(+atanh 2^-i) 2^W), E-_i = round(e^(-atanh 2^-i) 2^W). Index 0 is unused (zeros).
    e^(+-atanh 2^-i) = (1 +- 2^-i) / sqrt(1 - 2^-2i): the CORDIC micro-rotation followed by its scale correction."""
    W = fo + guard
    A = [0] + [_rnd(math.atanh(2.0 ** -i) * 2 ** W) for i in range(1, W + 1)]
    Ep = [0] + [_rnd(math.exp(math.atanh(2.0 ** -i)) * 2 ** W) for i in range(1, W + 1)]
    Em = [0] + [_rnd(math.exp(-math.atanh(2.0 ** -i)) * 2 ** W) for i in range(1, W + 1)]
    return {"W": W, "A": A, "Ep": Ep, "Em": Em, "L": _rnd(math.log(2.0) * 2 ** W)}


def recode_exp(n, c, fo, guard=3, stop_bits=None, max_iters=None, const_frac=16, return_iters=False):
    """C2: angle-recoding hyperbolic CORDIC (after Wu et al. 2021 and Wang et al. 2026), one datapath.
    After the range reduction of C1 the residual angle z = -r is driven to zero greedily: each step takes the
    micro-rotation index i whose angle is nearest to |z| (nearest power of two of |z|, from its two leading bits)
    and multiplies Y by e^(sign(z) atanh 2^-i). It stops when |z| < 2^(W - stop_bits) (default stop_bits = fo + 1)
    or after max_iters steps (default W + 2). The number of steps depends on the input."""
    n = _as_int(n)
    k = recode_constants(fo, guard)
    W = k["W"]
    s = fo + 1 if stop_bits is None else stop_bits
    thr = 1 << max(W - s, 0)
    M = W + 2 if max_iters is None else max_iters
    C = _rnd(c * 2 ** (W + const_frac))
    Z = _round_shift(n * C, const_frac)
    q = Z // k["L"]
    r = Z - q * k["L"]
    A = np.array(k["A"], dtype=np.int64)
    Ep = np.array(k["Ep"], dtype=np.int64)
    Em = np.array(k["Em"], dtype=np.int64)
    Y = np.full(n.shape, 1 << W, dtype=np.int64)
    z = -r
    iters = np.zeros(n.shape, dtype=np.int64)
    under = q > fo + 1                           # the output is 0: no step is made
    for _ in range(M):
        a = np.abs(z)
        act = (a >= thr) & ~under
        if not act.any():
            break
        p = np.frexp(np.maximum(a, 1).astype(np.float64))[1].astype(np.int64)     # bit length of a
        second = np.where(p >= 2, np.right_shift(a, np.maximum(p - 2, 0)) & 1, 0)   # the bit below the leading one
        i = np.clip(W - (p - 1) - second, 1, W)
        pos = z >= 0
        E = np.where(pos, Ep[i], Em[i])
        Y = np.where(act, np.right_shift(Y * E, W), Y)
        z = np.where(act, z - np.where(pos, A[i], -A[i]), z)
        iters = iters + act
    sh = np.where(under, 0, q + guard)
    y = _round_shift(Y, sh)
    y = np.where(under, 0, y)
    y = _out(_clamp(y, fo), n.shape)
    if return_iters:
        return y, _out(iters, n.shape)
    return y


def pow2_table(fo, guard, frac_bits, mode):
    W = fo + guard
    F = frac_bits
    f = np.arange(1 << F, dtype=np.int64)
    if mode == "table":
        return np.array([_rnd(2.0 ** (-j / 2 ** F) * 2 ** W) for j in range(1 << F)], dtype=np.int64)
    if mode == "linear":
        return (1 << W) - np.right_shift(np.left_shift(f, W), F + 1)
    raise ValueError(mode)


def pow2_exp(n, c, fo, guard=3, frac_bits=4, mode="table", const_frac=16):
    """B4: e^(-x) = 2^(-x log2 e): U = n*Cu (F fraction bits), shift by the integer part, table (or linear
    approximation) for the fraction."""
    n = _as_int(n)
    W = fo + guard
    F = frac_bits
    Cu = _rnd(c * math.log2(math.e) * 2 ** (F + const_frac))
    U = _round_shift(n * Cu, const_frac)
    q = np.right_shift(U, F)
    f = U & ((1 << F) - 1)
    T = pow2_table(fo, guard, F, mode)[f]
    sh = q + guard
    under = sh > W + 1
    y = _round_shift(T, np.where(under, 0, sh))
    y = np.where(under, 0, y)
    return _out(_clamp(y, fo), n.shape)


def shift_decay_trace(k, steps, fo, guard=3, rounding="floor"):
    """B2: trace set to 2^W at a spike, Y -= Y >> k every step (or rounded). Returns output codes for t=0..steps."""
    k, steps, fo, guard = int(k), int(steps), int(fo), int(guard)
    W = fo + guard
    Y = 1 << W
    out = np.empty(steps + 1, dtype=np.int64)
    for t in range(steps + 1):
        out[t] = (Y + (1 << (guard - 1))) >> guard if guard > 0 else Y
        Y = shift_decay_step(Y, k, rounding)
    return _clamp(out, fo)


def shift_decay_step(Y, k, rounding="floor"):
    """One time step of the B2 trace: Y minus Y/2^k, with the decrement rounded down ("floor"), to nearest ("round")
    or up ("ceil"). Only "ceil" always reaches zero; "floor" stops below 2^k and "round" below 2^(k-1).
    Y and k are Python or numpy integer scalars (Y may also be an integer array)."""
    k = int(k)
    Y = int(Y) if np.ndim(Y) == 0 else np.asarray(Y, dtype=np.int64)
    if rounding == "floor":
        return Y - (Y >> k)
    if rounding == "round":
        return Y - ((Y + (1 << (k - 1))) >> k)
    if rounding == "ceil":
        return Y - ((Y + (1 << k) - 1) >> k)
    raise ValueError(rounding)


def shift_decay_c_eff(k):
    """The exact decay constant per step that the shift-decay trace approximates: -ln(1 - 2^-k)."""
    return -math.log(1.0 - 2.0 ** (-k))


def error_stats(y, ref):
    e = np.asarray(y, dtype=np.int64) - np.asarray(ref, dtype=np.int64)
    a = np.abs(e)
    return {"max_abs": int(a.max()) if a.size else 0, "mean_abs": float(a.mean()) if a.size else 0.0,
            "exact_frac": float((e == 0).mean()) if e.size else 1.0}


def bias_stats(y, n, c, fo):
    """Signed error against the exact real value, in output LSBs: mean over all inputs (bias), mean over the inputs
    with n c <= 2 (the first two time constants, where a trace is read most often), and the RMS error."""
    y = np.asarray(y, dtype=np.float64)
    n = np.asarray(n, dtype=np.float64)
    e = y - np.exp(-n * c) * float(1 << fo)
    first = n * c <= 2.0
    return {"bias": float(e.mean()), "bias_2tau": float(e[first].mean()) if first.any() else 0.0,
            "rms": float(np.sqrt((e * e).mean()))}
