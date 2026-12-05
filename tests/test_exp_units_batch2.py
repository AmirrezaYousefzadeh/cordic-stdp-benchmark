"""Tests for the batch-2 units of model/exp_units.py against specs/exp_units_batch2.md (draft 2, 2026-12-04).

Written by the test agent from specs/exp_units_batch2.md and specs/exp_units.md (draft 3) only; the
implementation was not read.

The `spec_*` functions below are an independent re-implementation of the batch-2 spec: deliberately simple
per-input loops on Python ints that follow the numbered steps literally.  The bit-exact tests (property 9)
require the module to give identical output codes, and identical step counts for C2.  The other tests check
properties 1-8 on the grids the spec names, and the argument handling (as in batch 1).

Readings the tests rely on.  The points marked [A] are not stated in the spec; the tests take the most literal
reading, each in a test of its own where possible, and the test report lists them.
  * Constants: round(v) is floor(v + 1/2) of the float64 value; E+_i and E-_i are exp(+atanh(2^-i)) and
    exp(-atanh(2^-i)) times 2^W.  The test settings have no constant near a rounding tie (checked).  C and
    Ct = c 2^(W+P) are exact products, so there the rule floor(v + 1/2) also settles an exact tie (the two
    tie tests, and a few grid settings).
  * Shifts: floor shifts, also of a negative value (the C3 tail gives Y < 0 when (n mod 2^tb) c > 1; the
    output is then limited to 0).  A rounding shift by 0 adds nothing.
  * [A1] C2, spec draft 4 (changed by the coordinator on 2026-12-05 together with the model and the spec): an
    input with q > Fo + 1 (output 0, step 4) makes no step and reports 0 steps
    (test_recode_steps_where_output_underflows). Draft 3 counted the steps of such inputs.
  * [A2] C2: stop_bits = 0 and max_iters = 0 are values like any other (T = 2^W and M = 0: no steps); only
    None selects the defaults.  stop_bits > W gives T = 1 (test_recode_edge_parameters_bit_exact).
  * [A3] C2 with return_iters=True returns a tuple of two int64 arrays with the shape of n.
  * [A4] spt_approx(v, t) and shift_decay_step(Y, k, rounding) take integer scalars and return an integer
    (Python int, numpy integer or 0-d integer array are all accepted here).  shift_decay_step also takes
    numpy integer scalars (batch 1, 3.6: "B2 takes Python or numpy integer scalars").  A negative v follows
    the same rule of spt_approx (test_spt_approx_negative_values).
  * [A5] Property 7 "from the same start value": 2^W and other non-negative integers.  Property 8 "the error
    stays in": every t from 0 until the trace has been 0 for a while.
  * [A6] "Arrays of any shape" includes the 0-d array, which gives a 0-d int64 array (batch 1, 3.6).
  * The default max_iters = W + 2 cannot be observed: the loop needs at most about W/2 + 1 steps.  Explicit
    limits are tested.
"""
import math
import sys

import numpy as np
import pytest

sys.path.insert(0, "/media/amir/CORDIC")
from model.exp_units import (  # noqa: E402
    bitprod_exp,
    recode_exp,
    shift_decay_step,
    shift_decay_trace,
    spt_approx,
)

LN2 = math.log(2.0)

# Property 4 grid
P4_FO = list(range(2, 17))
P4_C = [1 / 40, 1 / 32, 1 / 20, 1 / 16, 0.25 / 2 ** 4, 3 / 2 ** 8, 0.25 / 2 ** 8, 2.0 ** -8, 2.0 ** -12]
P4_IDS = ["c=1/40", "c=1/32", "c=1/20", "c=1/16", "c=0.25/2^4", "c=3/2^8", "c=0.25/2^8", "c=2^-8", "c=2^-12"]
# extra constants for the bit-exact tests (not powers of two, small and large)
C_EXTRA = [0.0037, 0.0371, 0.2, 0.9, 1.7]
C_ALL = P4_C + C_EXTRA
C_ALL_IDS = P4_IDS + ["c=%g" % c for c in C_EXTRA]
N16 = 2 ** 16 - 1
INT_DTYPES = [np.int8, np.int16, np.int32, np.int64, np.uint8, np.uint16, np.uint32, np.uint64]
ROUNDINGS = ["floor", "round", "ceil"]


def n_top(fo, c):
    """Upper end of the property-4 input range, ceil((Fo+2) ln2 / c)."""
    return math.ceil((fo + 2) * LN2 / c)


def bitexact_inputs(fo, c, seed, dense=300, spread=500, extra=120):
    """Sorted, unique input codes for the bit-exact tests: 0 ... dense; `spread` random codes over
    0 ... 2 n_top + 20 (through the underflow region); the codes around every multiple of ln2 / c (the
    range-reduction boundaries of C2, q = 1 ... Fo + 3); `extra` random codes up to 2^16 - 1; the two ends."""
    rng = np.random.default_rng(seed)
    top = 2 * n_top(fo, c) + 20
    edges = [round(q * LN2 / c) + d for q in range(1, fo + 4) for d in (-2, -1, 0, 1, 2)]
    parts = [np.arange(0, dense + 1), rng.integers(0, top + 1, size=spread), np.array(edges, dtype=np.int64),
             rng.integers(0, N16 + 1, size=extra), [top, N16]]
    n = np.unique(np.concatenate(parts))
    return n[n >= 0].astype(np.int64)


def range_inputs(fo, c, seed=0):
    """Input codes for the range tests: 0 ... min(2 n_top + 50, 1200), 400 random codes through the underflow
    region and 300 random codes up to 2^16 - 1."""
    rng = np.random.default_rng(1000 * fo + seed)
    top = 2 * n_top(fo, c) + 50
    parts = [np.arange(0, min(top, 1200) + 1), rng.integers(0, top + 1, size=400),
             rng.integers(0, N16 + 1, size=300), [top, N16]]
    return np.unique(np.concatenate(parts)).astype(np.int64)


# ---------------------------------------------------------------------------------------------------
# Independent re-implementation of the spec
# ---------------------------------------------------------------------------------------------------

def rhu(v):
    """Spec round of a constant: round half up, floor(v + 1/2)."""
    return math.floor(v + 0.5)


def rhe(v):
    """Round half to even (Python round); only used to show that a tie test separates the two rules."""
    return round(v)


def near_tie(v):
    """True if float v is so close to k + 1/2 that a float64 computed another way could round differently.

    An exact tie k + 1/2 with k odd is not flagged: half up, half even and half away from zero all give
    k + 1 (exact ties only occur for C and Ct = c 2^(W+P), which every implementation computes exactly).
    """
    gap = abs(v - math.floor(v) - 0.5)
    if gap == 0.0 and math.floor(v) % 2 == 1:
        return False
    return gap <= 256 * math.ulp(max(abs(v), 1.0))


def shr_round(v, s):
    """Rounding shift: (v + 2^(s-1)) >> s; a rounding shift by 0 adds nothing."""
    return v if s == 0 else (v + (1 << (s - 1))) >> s


def clamp(y, fo):
    return min(max(y, 0), 1 << fo)


def spec_recode(n, c, fo, guard=3, stop_bits=None, max_iters=None, const_frac=16, round_c=None):
    """C2 steps 1-5 for a 1-D sequence of codes, one input at a time.

    Returns (y, steps, underflow, raw): the output codes; the number of steps made for each input (the loop
    of step 3 runs for every input, also where step 4 then gives 0); the mask q > Fo + 1; and the float
    values of the constants before rounding.
    """
    round_c = rhu if round_c is None else round_c
    W = fo + guard
    P = const_frac
    raw = {"C": c * 2.0 ** (W + P), "L": LN2 * 2.0 ** W}
    for i in range(1, W + 1):
        raw["A%d" % i] = math.atanh(2.0 ** -i) * 2.0 ** W
        raw["E+%d" % i] = math.exp(math.atanh(2.0 ** -i)) * 2.0 ** W
        raw["E-%d" % i] = math.exp(-math.atanh(2.0 ** -i)) * 2.0 ** W
    C = round_c(raw["C"])
    L = rhu(raw["L"])
    A = {i: rhu(raw["A%d" % i]) for i in range(1, W + 1)}
    Ep = {i: rhu(raw["E+%d" % i]) for i in range(1, W + 1)}
    Em = {i: rhu(raw["E-%d" % i]) for i in range(1, W + 1)}
    s = fo + 1 if stop_bits is None else stop_bits
    T = 1 << max(W - s, 0)
    M = W + 2 if max_iters is None else max_iters
    ys, counts, under = [], [], []
    for v in np.asarray(n).tolist():
        Z = shr_round(v * C, P)  # step 1
        q = Z // L
        r = Z - q * L
        Y = 1 << W  # step 3
        z = -r
        made = 0
        while q <= fo + 1 and abs(z) >= T and made < M:  # draft 4: no step when the output underflows
            a = abs(z)
            p = a.bit_length()
            b = (a >> (p - 2)) & 1 if p >= 2 else 0
            i = W - (p - 1) - b
            i = min(max(i, 1), W)
            if z >= 0:
                Y = (Y * Ep[i]) >> W
                z = z - A[i]
            else:
                Y = (Y * Em[i]) >> W
                z = z + A[i]
            made += 1
        if q > fo + 1:  # step 4
            ys.append(0)
        else:
            ys.append(clamp(shr_round(Y, q + guard), fo))
        counts.append(made)
        under.append(q > fo + 1)
    return (np.array(ys, dtype=np.int64), np.array(counts, dtype=np.int64),
            np.array(under, dtype=bool), raw)


def spec_spt(v, t):
    """C3 step 1, spt_approx(v, t): greedy sum of at most t signed powers of two."""
    if t is None:
        return v
    acc = 0
    for _ in range(t):
        r = v - acc
        if r == 0:
            break
        a = abs(r)
        p = a.bit_length() - 1
        e = p + 1 if 2 * a >= 3 * (1 << p) else p
        acc = acc + (1 if r > 0 else -1) * (1 << e)
    return acc


def spec_spt_steps(v):
    """Number of steps the greedy rule of spt_approx needs until the remainder is 0."""
    acc, made = 0, 0
    while acc != v:
        r = v - acc
        a = abs(r)
        p = a.bit_length() - 1
        e = p + 1 if 2 * a >= 3 * (1 << p) else p
        acc = acc + (1 if r > 0 else -1) * (1 << e)
        made += 1
    return made


def spec_bitprod(n, c, fo, guard=3, csd_terms=None, tail_bits=0, const_frac=16, round_c=None):
    """C3 steps 1-4 for a 1-D sequence of codes.  Returns (y, raw float constants that are used)."""
    round_c = rhu if round_c is None else round_c
    W = fo + guard
    P = const_frac
    tb = tail_bits
    vals = np.asarray(n).tolist()
    b = max(1, int(max(vals)).bit_length())
    raw = {"K%d" % k: math.exp(-(2 ** k) * c) * 2.0 ** W for k in range(tb, b)}
    K = {k: spec_spt(rhu(raw["K%d" % k]), csd_terms) for k in range(tb, b)}
    if tb > 0:
        raw["Ct"] = c * 2.0 ** (W + P)
        Ct = round_c(raw["Ct"])
    out = []
    for v in vals:
        Y = 1 << W  # step 2
        for k in range(tb, b):
            if (v >> k) & 1:
                Y = (Y * K[k]) >> W
        if tb > 0:  # step 3
            T = shr_round((v % (1 << tb)) * Ct, P)
            Y = Y - ((Y * T) >> W)
        out.append(clamp(shr_round(Y, guard), fo))  # step 4
    return np.array(out, dtype=np.int64), raw


def spec_b3(n, c, fo, guard=3):
    """The batch-1 unit B3 (specs/exp_units.md, section 2), written on its own for property 3."""
    W = fo + guard
    vals = np.asarray(n).tolist()
    b = max(1, int(max(vals)).bit_length())
    K = [rhu(math.exp(-(2 ** k) * c) * 2.0 ** W) for k in range(b)]
    out = []
    for v in vals:
        Y = 1 << W
        for k in range(b):
            if (v >> k) & 1:
                Y = (Y * K[k]) >> W
        out.append(clamp(shr_round(Y, guard), fo))
    return np.array(out, dtype=np.int64)


def spec_step(Y, k, rounding):
    """B2, one time step: Y - d."""
    if rounding == "floor":
        d = Y >> k
    elif rounding == "round":
        d = (Y + (1 << (k - 1))) >> k
    elif rounding == "ceil":
        d = (Y + (1 << k) - 1) >> k
    else:
        raise ValueError(rounding)
    return Y - d


def spec_trace(k, steps, fo, guard=3, rounding="floor"):
    """B2 trace: Y_0 = 2^W, one step per time step, output codes y_t = rounding shift of Y_t by g."""
    Y = 1 << (fo + guard)
    out = [shr_round(Y, guard)]
    for _ in range(steps):
        Y = spec_step(Y, k, rounding)
        out.append(shr_round(Y, guard))
    return np.array(out, dtype=np.int64)


def naf_weight(x):
    """Smallest number of signed powers of two that sum to x (nonzero digits of the non-adjacent form)."""
    x = abs(x)
    w = 0
    while x:
        if x & 1:
            x -= 2 - (x & 3)  # digit +1 if x mod 4 = 1, digit -1 if x mod 4 = 3
            w += 1
        x >>= 1
    return w


def nearest_pow2(v):
    """The power of two 2^e (e >= 0) nearest to v >= 1, by search; a tie goes to the larger one."""
    best = 1
    for e in range(1, v.bit_length() + 2):
        cand = 1 << e
        if abs(v - cand) <= abs(v - best):
            best = cand
    return best


# ---------------------------------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------------------------------

def check_int64_array(got, shape, what):
    assert isinstance(got, np.ndarray), "%s: returned %s, the spec says a numpy int64 array" % (what, type(got))
    assert got.dtype == np.int64, "%s: dtype %s, the spec says int64" % (what, got.dtype)
    assert got.shape == shape, "%s: shape %s, expected %s" % (what, got.shape, shape)


def check_no_near_tie(raw, what, skip=("C", "Ct")):
    """No constant of the setting may be near a rounding tie.  C and Ct = c 2^(W+P) are left out: a product
    with a power of two is exact in float64, so every implementation sees the same value and the rule
    floor(v + 1/2) settles it (a few grid settings have C or Ct exactly at k + 1/2, like the two tie tests)."""
    ties = {k: v for k, v in raw.items() if k not in skip and near_tie(v)}
    assert not ties, "test setting %s has float constants at a rounding tie %s; choose another setting" % (what, ties)


def mismatch_report(n, got, want, limit=6, name="got"):
    bad = np.flatnonzero(np.asarray(got) != np.asarray(want))
    first = ", ".join("n=%d: %s %d, spec %d" % (n[i], name, got[i], want[i]) for i in bad[:limit])
    return "%d of %d differ (%s)" % (bad.size, len(n), first)


def assert_bit_exact(got, want, n, what):
    check_int64_array(got, want.shape, what)  # the module's own return value, not converted
    assert np.array_equal(got, want), "%s: %s" % (what, mismatch_report(n, got, want))


def unpack_iters(res, shape, what):
    """recode_exp(..., return_iters=True) returns (y, steps).  y is checked as an int64 array; steps is
    converted to an array here (its type has its own tests) and must have one integer per input."""
    assert isinstance(res, tuple) and len(res) == 2, "%s: returned %s, the spec says (y, steps)" % (
        what, type(res).__name__)
    y, steps = res
    check_int64_array(y, shape, what + " y")
    steps = np.asarray(steps)
    assert steps.shape == shape, "%s: steps has shape %s, expected %s" % (what, steps.shape, shape)
    assert steps.dtype.kind in "iu", "%s: steps has dtype %s, expected integers" % (what, steps.dtype)
    return y, steps.astype(np.int64)


def check_recode(res, n, want_y, want_steps, under, what):
    """res = recode_exp(..., return_iters=True): identical output codes for every input, and identical step
    counts for every input with q <= Fo + 1 (the inputs with q > Fo + 1 have a test of their own, [A1])."""
    y, steps = unpack_iters(res, n.shape, what)
    assert np.array_equal(y, want_y), "%s, output codes: %s" % (what, mismatch_report(n, y, want_y))
    keep = ~under
    assert np.array_equal(steps[keep], want_steps[keep]), "%s, step counts: %s" % (
        what, mismatch_report(n[keep], steps[keep], want_steps[keep], name="steps"))


def as_int(x, what):
    """The value of a scalar integer result (Python int, numpy integer or 0-d integer array)."""
    ok = (isinstance(x, (int, np.integer)) and not isinstance(x, (bool, np.bool_))) or (
        isinstance(x, np.ndarray) and x.shape == () and x.dtype.kind in "iu")
    assert ok, "%s: returned %r (%s), expected an integer" % (what, x, type(x).__name__)
    return int(x)


def abs_err_vs_ref(y, n, c, fo):
    """|y - ref(n)| with ref = floor(2^Fo e^(-n c) + 1/2) in float64 (own computation, spec section 1).

    Where 2^Fo e^(-n c) is within 1e-9 of a half-integer, a float64 exp from another library could round the
    other way, so there the error against the nearer of the two candidates is taken.  Returns (|err|, ref,
    number of such borderline inputs).
    """
    v = (2.0 ** fo) * np.exp(-(np.asarray(n, dtype=np.float64) * c))
    ref = np.floor(v + 0.5).astype(np.int64)
    frac = (v + 0.5) - np.floor(v + 0.5)
    lo, hi = frac < 1e-9, frac > 1 - 1e-9
    err = np.abs(np.asarray(y) - ref)
    alt = np.where(lo, ref - 1, np.where(hi, ref + 1, ref))
    err = np.minimum(err, np.abs(np.asarray(y) - alt))
    return err, ref, int((lo | hi).sum())


def kw_text(kw):
    return ", ".join("%s=%s" % (k, v) for k, v in kw.items()) or "defaults"


# ---------------------------------------------------------------------------------------------------
# Property 1: output range (any setting)
# ---------------------------------------------------------------------------------------------------

RECODE_RANGE_SETTINGS = [
    {}, dict(guard=0), dict(guard=1, max_iters=1), dict(guard=2, stop_bits=2), dict(max_iters=0),
    dict(stop_bits=0), dict(guard=6, stop_bits=30), dict(const_frac=0), dict(guard=1, const_frac=1),
    dict(guard=5, const_frac=20, max_iters=3), dict(stop_bits=3, max_iters=2), dict(guard=0, max_iters=50),
]


@pytest.mark.parametrize("kw", RECODE_RANGE_SETTINGS, ids=kw_text)
def test_p1_recode_output_range_any_setting(kw):
    """Property 1 for C2: 0 <= y <= 2^Fo at any setting, Fo = 1, 2, 4, 9, 16, every c, inputs through the
    underflow region and up to 2^16 - 1."""
    for fo in (1, 2, 4, 9, 16):
        for c in C_ALL:
            n = range_inputs(fo, c)
            y = recode_exp(n, c, fo, **kw)
            what = "recode_exp(Fo=%d, c=%g, %s)" % (fo, c, kw_text(kw))
            check_int64_array(y, n.shape, what)
            assert y.min() >= 0 and y.max() <= 2 ** fo, "%s: outputs from %d to %d" % (what, y.min(), y.max())


@pytest.mark.parametrize("kw", RECODE_RANGE_SETTINGS, ids=kw_text)
def test_recode_makes_at_most_max_iters_steps(kw):
    """C2 step 3: at most M = max_iters steps are made (default W + 2), and never a negative number."""
    for fo in (1, 2, 4, 9, 16):
        W = fo + kw.get("guard", 3)
        M = W + 2 if kw.get("max_iters") is None else kw["max_iters"]
        for c in C_ALL:
            n = range_inputs(fo, c)
            what = "recode_exp(Fo=%d, c=%g, %s, return_iters=True)" % (fo, c, kw_text(kw))
            _, steps = unpack_iters(recode_exp(n, c, fo, return_iters=True, **kw), n.shape, what)
            assert steps.min() >= 0 and steps.max() <= M, "%s: steps from %d to %d, limit %d" % (
                what, steps.min(), steps.max(), M)


BITPROD_RANGE_SETTINGS = [
    dict(csd_terms=1), dict(csd_terms=2, guard=0), dict(csd_terms=5, guard=7), dict(tail_bits=1),
    dict(tail_bits=4, guard=0), dict(tail_bits=8), dict(tail_bits=16), dict(tail_bits=20),
    dict(csd_terms=1, tail_bits=3), dict(csd_terms=3, tail_bits=6, const_frac=0),
    dict(csd_terms=2, tail_bits=2, guard=1, const_frac=1), dict(tail_bits=5, const_frac=20, guard=5),
]


@pytest.mark.parametrize("kw", BITPROD_RANGE_SETTINGS, ids=kw_text)
def test_p1_bitprod_output_range_any_setting(kw):
    """Property 1 for C3: 0 <= y <= 2^Fo with csd_terms and tail_bits (also where the tail factor 1 - z is
    negative), Fo = 1, 2, 4, 9, 16, every c."""
    for fo in (1, 2, 4, 9, 16):
        for c in C_ALL:
            n = range_inputs(fo, c)
            y = bitprod_exp(n, c, fo, **kw)
            what = "bitprod_exp(Fo=%d, c=%g, %s)" % (fo, c, kw_text(kw))
            check_int64_array(y, n.shape, what)
            assert y.min() >= 0 and y.max() <= 2 ** fo, "%s: outputs from %d to %d" % (what, y.min(), y.max())


def test_p1_trace_ceil_output_range():
    """Property 1 for B2 with "ceil": 0 <= y_t <= 2^Fo, y_0 = 2^Fo and y_t non-increasing (k = 1 ... 12,
    guard 0 ... 8)."""
    for k in (1, 2, 3, 4, 5, 6, 7, 9, 12):
        for fo in (2, 4, 8, 12, 16):
            for g in (0, 1, 3, 5, 8):
                steps = min(4 * 2 ** k * (fo + 2), 4000)
                y = shift_decay_trace(k, steps, fo, guard=g, rounding="ceil")
                what = "shift_decay_trace(k=%d, Fo=%d, guard=%d, ceil)" % (k, fo, g)
                check_int64_array(y, (steps + 1,), what)
                assert y.min() >= 0 and y.max() <= 2 ** fo, what
                assert y[0] == 2 ** fo, what
                assert np.all(np.diff(y) <= 0), what


# ---------------------------------------------------------------------------------------------------
# Property 2: zero input
# ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("kw", RECODE_RANGE_SETTINGS, ids=kw_text)
def test_p2_recode_zero_input(kw):
    """Property 2: recode_exp gives y(0) = 2^Fo exactly and makes 0 steps for n = 0 (alone and in a batch)."""
    zero = np.array([0], dtype=np.int64)
    batch = np.array([977, 0, 3, 65535, 0, 41], dtype=np.int64)
    for fo in (1, 2, 3, 5, 8, 12, 16):
        for c in C_ALL:
            what = "recode_exp(Fo=%d, c=%g, %s)" % (fo, c, kw_text(kw))
            y, steps = unpack_iters(recode_exp(zero, c, fo, return_iters=True, **kw), (1,), what)
            assert y[0] == 2 ** fo and steps[0] == 0, "%s: y(0)=%d, steps(0)=%d" % (what, y[0], steps[0])
            assert recode_exp(zero, c, fo, **kw)[0] == 2 ** fo, what
            y, steps = unpack_iters(recode_exp(batch, c, fo, return_iters=True, **kw), batch.shape, what)
            assert y[1] == 2 ** fo and y[4] == 2 ** fo and steps[1] == 0 and steps[4] == 0, what


@pytest.mark.parametrize("csd_terms", [None, 1, 2, 3, 4, 5])
def test_p2_bitprod_zero_input(csd_terms):
    """Property 2: bitprod_exp gives y(0) = 2^Fo exactly for any csd_terms and any tail_bits."""
    zero = np.array([0], dtype=np.int64)
    batch = np.array([977, 0, 3, 65535, 0, 41], dtype=np.int64)
    for fo in (1, 4, 8, 16):
        for c in C_ALL:
            for tb in (0, 1, 3, 8, 16):
                for guard, P in ((3, 16), (0, 16), (5, 0)):
                    what = "bitprod_exp(Fo=%d, c=%g, guard=%d, csd_terms=%s, tail_bits=%d, const_frac=%d)" % (
                        fo, c, guard, csd_terms, tb, P)
                    y = bitprod_exp(zero, c, fo, guard=guard, csd_terms=csd_terms, tail_bits=tb, const_frac=P)
                    assert y[0] == 2 ** fo, "%s: y(0)=%d" % (what, y[0])
                y = bitprod_exp(batch, c, fo, csd_terms=csd_terms, tail_bits=tb)
                assert y[1] == 2 ** fo and y[4] == 2 ** fo, "bitprod_exp(Fo=%d, c=%g, csd_terms=%s, tail_bits=%d)" % (
                    fo, c, csd_terms, tb)


# ---------------------------------------------------------------------------------------------------
# Property 3: batch-1 compatibility of bitprod_exp
# ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("c", C_ALL, ids=C_ALL_IDS)
def test_p3_bitprod_default_arguments_are_batch1_b3(c):
    """Property 3: with the default csd_terms and tail_bits, bitprod_exp(n, c, fo, guard) is the batch-1 unit
    B3 (own re-implementation of B3), whether the new arguments are left out or given their default values.
    const_frac belongs to the tail only and changes nothing without one."""
    for fo, guard in [(2, 3), (4, 3), (7, 3), (10, 3), (13, 3), (16, 3), (4, 1), (9, 5), (16, 0), (12, 8)]:
        n = bitexact_inputs(fo, c, seed=fo + guard)
        want = spec_b3(n, c, fo, guard)
        what = "bitprod_exp(Fo=%d, guard=%d, c=%g" % (fo, guard, c)
        if guard == 3:
            assert_bit_exact(bitprod_exp(n, c, fo), want, n, what + ") without keywords")
        assert_bit_exact(bitprod_exp(n, c, fo, guard), want, n, what + ") positional guard")
        assert_bit_exact(bitprod_exp(n, c, fo, guard=guard, csd_terms=None, tail_bits=0), want, n,
                         what + ", csd_terms=None, tail_bits=0)")
        assert_bit_exact(bitprod_exp(n, c, fo, guard=guard, const_frac=5), want, n, what + ", const_frac=5)")


# ---------------------------------------------------------------------------------------------------
# Property 4: accuracy, step count and shape of C2 at the default settings
# ---------------------------------------------------------------------------------------------------

_P4_CACHE = {}


def p4_out(c, fo):
    """Module output on the property-4 grid at the default settings: n = 0 ... ceil((Fo+2) ln2 / c)."""
    key = (c, fo)
    if key not in _P4_CACHE:
        n = np.arange(0, n_top(fo, c) + 1, dtype=np.int64)
        what = "recode_exp(Fo=%d, c=%g, return_iters=True)" % (fo, c)
        y, steps = unpack_iters(recode_exp(n, c, fo, return_iters=True), n.shape, what)
        _P4_CACHE[key] = (n, y, steps)
    return _P4_CACHE[key]


@pytest.mark.parametrize("c", P4_C, ids=P4_IDS)
def test_p4_recode_accuracy_default_settings(c):
    """Property 4: max |err| <= 1 output LSB for Fo = 2 ... 16 over n = 0 ... ceil((Fo+2) ln2 / c)."""
    bad, borderline = [], 0
    for fo in P4_FO:
        n, y, _ = p4_out(c, fo)
        err, ref, nb = abs_err_vs_ref(y, n, c, fo)
        borderline += nb
        if err.max() > 1:
            i = int(np.argmax(err))
            spec_err = int(abs_err_vs_ref(spec_recode(n, c, fo)[0], n, c, fo)[0].max())
            bad.append("Fo=%d: max|err|=%d at n=%d (y=%d, ref=%d); spec re-implementation max|err|=%d"
                       % (fo, err.max(), n[i], y[i], ref[i], spec_err))
    assert not bad, "recode_exp %s: %s" % (c, "; ".join(bad))
    assert borderline <= 3, "too many borderline reference values (%d); the tolerance would hide errors" % borderline


@pytest.mark.parametrize("c", P4_C, ids=P4_IDS)
def test_p4_recode_steps_at_most_fo(c):
    """Property 4: steps <= Fo for every input of the grid (default settings)."""
    bad = []
    for fo in P4_FO:
        n, _, steps = p4_out(c, fo)
        if steps.max() > fo or steps.min() < 0:
            i = int(np.argmax(steps))
            bad.append("Fo=%d: %d steps at n=%d (min %d); spec re-implementation max %d"
                       % (fo, steps[i], n[i], steps.min(), spec_recode(n, c, fo)[1].max()))
    assert not bad, "recode_exp %s: %s" % (c, "; ".join(bad))


@pytest.mark.parametrize("c", P4_C, ids=P4_IDS)
def test_p4_recode_never_rises_by_more_than_one(c):
    """Property 4: y(n2) <= y(n1) + 1 for all n1 < n2 of the grid (default settings)."""
    bad = []
    for fo in P4_FO:
        n, y, _ = p4_out(c, fo)
        runmin = np.minimum.accumulate(y)
        rise = y[1:] - runmin[:-1]
        if rise.max() > 1:
            i = int(np.argmax(rise)) + 1
            bad.append("Fo=%d: y(%d)=%d is %d above an earlier output" % (fo, n[i], y[i], rise.max()))
    assert not bad, "recode_exp %s: %s" % (c, "; ".join(bad))


# ---------------------------------------------------------------------------------------------------
# Property 5: accuracy of C3 with a tail
# ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("F", [8, 12])
def test_p5_bitprod_tail_accuracy(F):
    """Property 5: c = 2^-F, Fo = F, guard 3, n = 0 ... 8 2^F - 1: max |err| <= 1 for tail_bits <= F/2."""
    c = 2.0 ** -F
    n = np.arange(0, 8 * 2 ** F, dtype=np.int64)
    bad, borderline = [], 0
    for tb in range(0, F // 2 + 1):
        y = bitprod_exp(n, c, F, guard=3, tail_bits=tb)
        check_int64_array(y, n.shape, "bitprod_exp(F=%d, tail_bits=%d)" % (F, tb))
        err, ref, nb = abs_err_vs_ref(y, n, c, F)
        borderline += nb
        if err.max() > 1:
            i = int(np.argmax(err))
            spec_err = int(abs_err_vs_ref(spec_bitprod(n, c, F, 3, None, tb)[0], n, c, F)[0].max())
            bad.append("tail_bits=%d: max|err|=%d at n=%d (y=%d, ref=%d); spec re-implementation max|err|=%d"
                       % (tb, err.max(), n[i], y[i], ref[i], spec_err))
    assert not bad, "bitprod_exp F=%d: %s" % (F, "; ".join(bad))
    assert borderline <= 3, "too many borderline reference values (%d)" % borderline


# ---------------------------------------------------------------------------------------------------
# Property 6 and bit-exactness of spt_approx
# ---------------------------------------------------------------------------------------------------

def spt_values():
    """0 ... 1024, the values around 2^j and 3 2^j (the ties of the selection rule) up to 2^40, and random
    values below 2^20 and below 2^40."""
    rng = np.random.default_rng(6)
    vals = set(range(0, 1025))
    for j in range(0, 41):
        for d in (-2, -1, 0, 1, 2):
            vals.add((1 << j) + d)
            vals.add(3 * (1 << j) + d)
    vals.update(int(x) for x in rng.integers(0, 2 ** 20, size=500))
    vals.update(int(x) for x in rng.integers(0, 2 ** 40, size=500))
    return sorted(v for v in vals if v >= 0)


SPT_V = spt_values()
_SPT_CACHE = {}


def mod_spt(v, t):
    """The module's spt_approx(v, t) as a Python int (cached)."""
    key = (v, t)
    if key not in _SPT_CACHE:
        _SPT_CACHE[key] = as_int(spt_approx(v, t), "spt_approx(%d, %s)" % (v, t))
    return _SPT_CACHE[key]


def spt_t_range(v):
    """t = 1 ... two more than the greedy rule needs for v."""
    return range(1, spec_spt_steps(v) + 3)


def test_spt_approx_bit_exact():
    """C3 step 1: spt_approx(v, t) against the literal loop, for every t up to two more than the greedy rule
    needs and for large t; t = None returns v."""
    bad = []
    for v in SPT_V:
        if as_int(spt_approx(v, None), "spt_approx(%d, None)" % v) != v:
            bad.append("spt_approx(%d, None) = %s" % (v, spt_approx(v, None)))
        for t in list(spt_t_range(v)) + [30, 64]:
            got, want = mod_spt(v, t), spec_spt(v, t)
            if got != want:
                bad.append("spt_approx(%d, %d) = %d, spec %d" % (v, t, got, want))
    assert not bad, "%d differ: %s" % (len(bad), "; ".join(bad[:8]))


def test_spt_approx_negative_values():
    """[A4] The rule of spt_approx is written with sign(r) and |r|, so it also defines the result for v < 0:
    the mirror image of the result for -v."""
    rng = np.random.default_rng(16)
    vals = list(range(1, 200)) + [3 << j for j in range(1, 30)] + [int(x) for x in rng.integers(1, 2 ** 30, size=200)]
    bad = []
    for v in vals:
        for t in (1, 2, 3, 4, 5, 9, 40):
            want = spec_spt(-v, t)
            assert want == -spec_spt(v, t)
            got = as_int(spt_approx(-v, t), "spt_approx(%d, %d)" % (-v, t))
            if got != want:
                bad.append("spt_approx(%d, %d) = %d, spec %d" % (-v, t, got, want))
    assert not bad, "%d differ: %s" % (len(bad), "; ".join(bad[:8]))


def test_p6_spt_uses_at_most_t_signed_powers_of_two():
    """Property 6: the result is a sum of at most t signed powers of two (its minimal signed-digit form, the
    non-adjacent form, has at most t nonzero digits)."""
    bad = []
    for v in SPT_V:
        for t in spt_t_range(v):
            got = mod_spt(v, t)
            if naf_weight(got) > t:
                bad.append("spt_approx(%d, %d) = %d needs %d terms" % (v, t, got, naf_weight(got)))
    assert not bad, "%d results: %s" % (len(bad), "; ".join(bad[:8]))


def test_p6_spt_error_does_not_increase_with_t():
    """Property 6: |v - spt_approx(v, t)| does not increase with t."""
    bad = []
    for v in SPT_V:
        errs = [abs(v - mod_spt(v, t)) for t in spt_t_range(v)]
        for j in range(1, len(errs)):
            if errs[j] > errs[j - 1]:
                bad.append("v=%d: |error| %d at t=%d, %d at t=%d" % (v, errs[j - 1], j, errs[j], j + 1))
    assert not bad, "%d cases: %s" % (len(bad), "; ".join(bad[:8]))


def test_p6_spt_exact_once_t_reaches_greedy_steps():
    """Property 6: spt_approx(v, t) = v as soon as t reaches the number of steps the greedy rule needs for v
    (and for every larger t); with fewer terms the greedy rule has not reached v yet."""
    bad = []
    for v in SPT_V:
        s = spec_spt_steps(v)
        for t in (s, s + 1, s + 2, s + 9, 64):
            if t >= 1 and mod_spt(v, t) != v:
                bad.append("spt_approx(%d, %d) = %d, greedy rule needs %d steps" % (v, t, mod_spt(v, t), s))
        for t in range(1, s):
            if mod_spt(v, t) == v:
                bad.append("spt_approx(%d, %d) is already %d, greedy rule needs %d steps" % (v, t, v, s))
    assert not bad, "%d cases: %s" % (len(bad), "; ".join(bad[:8]))


def test_p6_spt_one_term_is_nearest_power_of_two():
    """Property 6: for v >= 1 and t = 1 the result is the power of two nearest to v; a tie goes up."""
    bad = []
    for v in SPT_V:
        if v >= 1 and mod_spt(v, 1) != nearest_pow2(v):
            bad.append("spt_approx(%d, 1) = %d, nearest power of two %d" % (v, mod_spt(v, 1), nearest_pow2(v)))
    assert not bad, "%d cases: %s" % (len(bad), "; ".join(bad[:8]))
    ties = [v for v in SPT_V if v >= 3 and v % 3 == 0 and (v // 3) & (v // 3 - 1) == 0]
    assert len(ties) >= 40  # the values 3 2^j, midway between 2^(j+1) and 2^(j+2), are in the set
    assert all(nearest_pow2(v) == 4 * (v // 3) for v in ties)


# ---------------------------------------------------------------------------------------------------
# Property 7: ordering of the three B2 roundings
# ---------------------------------------------------------------------------------------------------

def mod_step(Y, k, rounding):
    return as_int(shift_decay_step(Y, k, rounding), "shift_decay_step(%d, %d, %r)" % (Y, k, rounding))


@pytest.mark.parametrize("k", [1, 2, 3, 4, 5, 6, 8])
def test_p7_b2_ordering_and_end_values(k):
    """Property 7: from the same start value, Y_ceil(t) <= Y_round(t) <= Y_floor(t) for every t and each
    sequence is non-increasing; "ceil" reaches 0 and stays there, "floor" stops at a value below 2^k and
    "round" at a value below 2^(k-1).  Start values: 2^W and other non-negative integers [A5]."""
    rng = np.random.default_rng(70 + k)
    starts = [1 << w for w in (4, 9, 14, 19)] + [int(x) for x in rng.integers(1, 2 ** 19, size=4)]
    starts += [0, 1, (1 << k) - 1, 1 << k, (1 << k) + 1, 3 << k]
    for y0 in starts:
        n_steps = (1 << k) * (y0.bit_length() + 4) + 16  # more than any of the three sequences needs to stop
        yc = yr = yf = y0
        for t in range(1, n_steps + 1):
            nc, nr, nf = mod_step(yc, k, "ceil"), mod_step(yr, k, "round"), mod_step(yf, k, "floor")
            assert nc <= yc and nr <= yr and nf <= yf, "k=%d start %d, t=%d: a sequence increases" % (k, y0, t)
            assert 0 <= nc <= nr <= nf, "k=%d start %d, t=%d: ceil %d, round %d, floor %d" % (k, y0, t, nc, nr, nf)
            yc, yr, yf = nc, nr, nf
        what = "k=%d start %d after %d steps" % (k, y0, n_steps)
        assert yc == 0 and mod_step(0, k, "ceil") == 0, "%s: ceil is at %d" % (what, yc)
        assert yf < 2 ** k and mod_step(yf, k, "floor") == yf, "%s: floor is at %d" % (what, yf)
        assert yr < 2 ** (k - 1) and mod_step(yr, k, "round") == yr, "%s: round is at %d" % (what, yr)


def test_p7_trace_codes_keep_the_ordering():
    """Property 7 seen through shift_decay_trace (start 2^W): the output codes keep the order
    ceil <= round <= floor, each is non-increasing, and the "ceil" codes reach 0 and stay there."""
    for k in (1, 2, 4, 6):
        for fo in (4, 8, 12):
            for g in (0, 3, k):
                W = fo + g
                steps = (1 << k) * (W + 5) + 16
                yc, yr, yf = (shift_decay_trace(k, steps, fo, guard=g, rounding=r) for r in ("ceil", "round", "floor"))
                what = "k=%d Fo=%d guard=%d" % (k, fo, g)
                for y in (yc, yr, yf):
                    check_int64_array(y, (steps + 1,), "shift_decay_trace " + what)
                    assert np.all(np.diff(y) <= 0), what
                assert np.all(yc <= yr) and np.all(yr <= yf), what
                assert np.all(yc[-(1 << k):] == 0), "%s: the ceil trace does not end at 0" % what


# ---------------------------------------------------------------------------------------------------
# Property 8: B2 "ceil" against the exact decay
# ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("k", [4, 5, 6])
@pytest.mark.parametrize("fo", [4, 8, 12])
def test_p8_b2_ceil_against_exact_decay(k, fo):
    """Property 8: trace started at 2^W with g = k.  The output code minus (1 - 2^-k)^t 2^Fo (a real number)
    stays in (-1.1, +0.5], and the raw value Y_ceil(t) never exceeds (1 - 2^-k)^t 2^W.  Both are compared in
    exact integer arithmetic ((1 - 2^-k)^t = (2^k - 1)^t / 2^(k t)); the bound +0.5 is reached exactly, e.g.
    at t = 1 for k = 5, Fo = 4.  Checked for every t until the trace has been 0 for a while [A5]."""
    g = k
    W = fo + g
    steps = (1 << k) * (W + 5) + 16
    y = shift_decay_trace(k, steps, fo, guard=g, rounding="ceil")
    what = "shift_decay_trace(k=%d, steps=%d, Fo=%d, guard=%d, ceil)" % (k, steps, fo, g)
    check_int64_array(y, (steps + 1,), what)
    assert y[-1] == 0, "%s does not reach 0" % what
    Y = 1 << W
    num, den = 1, 1  # (2^k - 1)^t and 2^(k t)
    spec_y = spec_trace(k, steps, fo, g, "ceil")
    lowest = 0.0
    for t in range(steps + 1):
        yt = int(y[t])
        assert yt == shr_round(Y, g), "%s: y_%d = %d, but the step function gives Y = %d, code %d" % (
            what, t, yt, Y, shr_round(Y, g))
        assert Y * den <= num << W, "k=%d Fo=%d t=%d: raw Y_ceil = %d is above the exact decay %.3f" % (
            k, fo, t, Y, (num << W) / den)
        diff = yt * den - (num << fo)  # err = diff / den
        assert 2 * diff <= den, "k=%d Fo=%d t=%d: error %.4f is above +0.5" % (k, fo, t, diff / den)
        assert 10 * diff > -11 * den, "k=%d Fo=%d t=%d: error %.4f is not above -1.1" % (k, fo, t, diff / den)
        lowest = min(lowest, (int(spec_y[t]) * den - (num << fo)) / den)
        Y = mod_step(Y, k, "ceil")
        num *= (1 << k) - 1
        den <<= k
    assert lowest < -0.8  # the spec trace does come close to the lower bound, so the bound is a real test


# ---------------------------------------------------------------------------------------------------
# Property 9: bit-exactness of C2 (recode_exp) against the spec re-implementation
# ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("c", C_ALL, ids=C_ALL_IDS)
def test_recode_bit_exact_defaults(c):
    """C2 at the default guard / stop_bits / max_iters / const_frac (call without keywords), Fo = 2 ... 16:
    output codes and step counts; the call without return_iters gives the same codes."""
    for fo in P4_FO:
        n = bitexact_inputs(fo, c, seed=fo)
        want_y, want_steps, under, raw = spec_recode(n, c, fo)
        what = "recode_exp(Fo=%d, c=%g)" % (fo, c)
        check_no_near_tie(raw, what)
        check_recode(recode_exp(n, c, fo, return_iters=True), n, want_y, want_steps, under, what)
        assert_bit_exact(recode_exp(n, c, fo), want_y, n, what + " without return_iters")


RECODE_SETTINGS = [
    # (fo, guard, c, stop_bits, max_iters, const_frac)
    # guard and const_frac
    (2, 1, 1 / 40, None, None, 16), (3, 2, 0.2, None, None, 8), (4, 1, 3 / 2 ** 8, None, None, 16),
    (5, 4, 0.2, None, None, 4), (6, 5, 0.9, None, None, 16), (7, 6, 1 / 16, None, None, 20),
    (8, 2, 0.0371, None, None, 12), (10, 1, 0.0037, None, None, 16), (11, 5, 1.7, None, None, 8),
    (12, 4, 2.0 ** -12, None, None, 12), (13, 4, 1 / 40, None, None, 12), (16, 6, 3 / 2 ** 8, None, None, 8),
    (16, 1, 0.9, None, None, 20), (16, 5, 0.0037, None, None, 1),
    # stop_bits below, at and above the default Fo + 1, and above W (T = 1)
    (8, 3, 1 / 20, 4, None, 16), (8, 3, 1 / 20, 8, None, 16), (8, 3, 1 / 20, 10, None, 16),
    (8, 3, 1 / 20, 11, None, 16), (8, 3, 1 / 20, 14, None, 16), (12, 3, 0.0371, 6, None, 16),
    (12, 3, 0.0371, 12, None, 16), (12, 3, 0.0371, 15, None, 16), (12, 2, 1 / 32, 14, None, 8),
    (16, 3, 2.0 ** -8, 13, None, 16), (16, 3, 1 / 16, 19, None, 16), (16, 4, 0.2, 25, None, 16),
    (5, 3, 0.9, 1, None, 16), (6, 2, 0.25 / 2 ** 8, 3, None, 16),
    # max_iters (the limit is reached for max_iters up to about Fo/2)
    (8, 3, 1 / 40, None, 1, 16), (8, 3, 1 / 40, None, 2, 16), (8, 3, 1 / 40, None, 3, 16),
    (8, 3, 1 / 40, None, 4, 16), (8, 3, 1 / 40, None, 5, 16), (12, 3, 3 / 2 ** 8, None, 2, 16),
    (12, 3, 3 / 2 ** 8, None, 6, 16), (16, 3, 1 / 16, None, 4, 16), (16, 3, 1 / 16, None, 7, 16),
    (16, 3, 1 / 16, None, 9, 16), (16, 3, 1 / 16, None, 40, 16),
    # all together
    (10, 2, 0.0371, 12, 3, 8), (14, 4, 0.2, 18, 5, 20), (16, 2, 1 / 40, 18, 6, 12), (9, 5, 0.9, 6, 2, 4),
    (7, 3, 2.0 ** -12, 10, 3, 16), (15, 3, 1.7, 12, 30, 16), (4, 6, 1 / 32, 10, 4, 2),
]


@pytest.mark.parametrize("fo,guard,c,stop_bits,max_iters,const_frac", RECODE_SETTINGS)
def test_recode_bit_exact_settings(fo, guard, c, stop_bits, max_iters, const_frac):
    """C2 at non-default guard / stop_bits / max_iters / const_frac (keywords): codes and step counts."""
    n = bitexact_inputs(fo, c, seed=fo * 31 + guard)
    want_y, want_steps, under, raw = spec_recode(n, c, fo, guard, stop_bits, max_iters, const_frac)
    what = "recode_exp(Fo=%d, guard=%d, c=%g, stop_bits=%s, max_iters=%s, const_frac=%d)" % (
        fo, guard, c, stop_bits, max_iters, const_frac)
    check_no_near_tie(raw, what)
    got = recode_exp(n, c, fo, guard=guard, stop_bits=stop_bits, max_iters=max_iters, const_frac=const_frac,
                     return_iters=True)
    check_recode(got, n, want_y, want_steps, under, what)
    plain = recode_exp(n, c, fo, guard=guard, stop_bits=stop_bits, max_iters=max_iters, const_frac=const_frac)
    assert_bit_exact(plain, want_y, n, what + " without return_iters")


def test_recode_settings_reach_the_step_limit():
    """The max_iters settings of the test above do cut the loop short (otherwise they would test nothing)."""
    cut = 0
    for fo, guard, c, stop_bits, max_iters, const_frac in RECODE_SETTINGS:
        if max_iters is None:
            continue
        n = bitexact_inputs(fo, c, seed=fo * 31 + guard)
        limited = spec_recode(n, c, fo, guard, stop_bits, max_iters, const_frac)
        free = spec_recode(n, c, fo, guard, stop_bits, None, const_frac)
        if not np.array_equal(limited[1], free[1]):
            assert limited[1].max() == max_iters
            cut += 1
    assert cut >= 10


@pytest.mark.parametrize("c", [1 / 40, 1 / 16, 3 / 2 ** 8, 2.0 ** -8, 0.0371, 0.9],
                         ids=["c=1/40", "c=1/16", "c=3/2^8", "c=2^-8", "c=0.0371", "c=0.9"])
def test_recode_steps_where_output_underflows(c):
    """[A1] C2 steps 3-5 for the inputs with q > Fo + 1: the loop of step 3 comes before the output rule of
    step 4 and has no condition on q, so these inputs make (and report) their steps although the output is 0.
    The message says whether the module reports 0 steps there instead."""
    for fo in (2, 4, 8, 12, 16):
        n = bitexact_inputs(fo, c, seed=fo + 500)
        _, want_steps, under, raw = spec_recode(n, c, fo)
        what = "recode_exp(Fo=%d, c=%g, return_iters=True)" % (fo, c)
        check_no_near_tie(raw, what)
        assert under.sum() >= 100 and not want_steps[under].any()  # draft 4: 0 steps where the output underflows
        y, steps = unpack_iters(recode_exp(n, c, fo, return_iters=True), n.shape, what)
        assert not y[under].any(), "%s: nonzero output for q > Fo + 1" % what
        assert np.array_equal(steps[under], want_steps[under]), (
            "%s, step counts for q > Fo + 1: %s [module reports 0 steps for all of them: %s]" % (
                what, mismatch_report(n[under], steps[under], want_steps[under], name="steps"),
                not steps[under].any()))


RECODE_EDGE = [
    dict(guard=0), dict(const_frac=0), dict(guard=0, const_frac=0), dict(max_iters=0), dict(stop_bits=0),
    dict(guard=0, max_iters=0), dict(guard=0, stop_bits=40), dict(guard=1, const_frac=1, max_iters=1),
    dict(guard=2, stop_bits=0, max_iters=5),
]


@pytest.mark.parametrize("kw", RECODE_EDGE, ids=kw_text)
def test_recode_edge_parameters_bit_exact(kw):
    """C2 with guard = 0, const_frac = 0 (a rounding shift by 0 adds nothing), and [A2] max_iters = 0
    (no step: Y stays 2^W) and stop_bits = 0 (T = 2^W, never reached): Fo = 1 ... 16."""
    for fo in (1, 2, 3, 4, 8, 12, 16):
        for c in (1 / 40, 1 / 20, 3 / 2 ** 8, 0.0037, 0.0371, 0.2, 0.9):
            n = bitexact_inputs(fo, c, seed=fo, dense=200, spread=300, extra=60)
            want_y, want_steps, under, raw = spec_recode(n, c, fo, **kw)
            what = "recode_exp(Fo=%d, c=%g, %s)" % (fo, c, kw_text(kw))
            check_no_near_tie(raw, what)
            check_recode(recode_exp(n, c, fo, return_iters=True, **kw), n, want_y, want_steps, under, what)
            if kw.get("max_iters") == 0 or kw.get("stop_bits") == 0:
                assert not want_steps.any()


def test_recode_zero_limits_differ_from_defaults():
    """[A2] The edge settings max_iters = 0 and stop_bits = 0 give other codes than the defaults, so the test
    above does tell 0 apart from None."""
    n = bitexact_inputs(10, 1 / 40, seed=3)
    dflt = spec_recode(n, 1 / 40, 10)
    for kw in (dict(max_iters=0), dict(stop_bits=0)):
        edge = spec_recode(n, 1 / 40, 10, **kw)
        assert not np.array_equal(edge[0], dflt[0]) and not np.array_equal(edge[1], dflt[1])


def test_recode_constant_round_half_up_on_tie():
    """C = round(c 2^(W+P)) when c 2^(W+P) is exactly k + 1/2 with k even: floor(v + 1/2) gives k + 1 (spec
    section 1 of batch 1), round-half-even would give k.  The last case is the plain one: c = 2^-12 and
    W + P = 11, where C = round(1/2) = 1."""
    cases = []
    for fo, guard, P in [(8, 3, 4), (6, 3, 2), (10, 2, 6)]:
        W = fo + guard
        k = int(0.03 * 2 ** (W + P)) // 2 * 2  # even
        c = (k + 0.5) / 2 ** (W + P)
        assert c * 2.0 ** (W + P) == k + 0.5
        cases.append((fo, guard, P, c))
    cases.append((8, 3, 0, 2.0 ** -12))
    for fo, guard, P, c in cases:
        n = np.arange(0, min(2 * n_top(fo, c), 6000) + 1, dtype=np.int64)
        want_y, want_steps, under, raw = spec_recode(n, c, fo, guard, None, None, P)
        check_no_near_tie(raw, "tie case", skip=("C",))
        other_y = spec_recode(n, c, fo, guard, None, None, P, round_c=rhe)[0]
        assert not np.array_equal(want_y, other_y)  # the case does tell the two rounding rules apart
        what = "recode_exp(Fo=%d, guard=%d, const_frac=%d, c=%r)" % (fo, guard, P, c)
        y, steps = unpack_iters(recode_exp(n, c, fo, guard=guard, const_frac=P, return_iters=True), n.shape, what)
        assert np.array_equal(y, want_y), "%s, C rounded half up: %s [matches round-half-even: %s]" % (
            what, mismatch_report(n, y, want_y), np.array_equal(y, other_y))
        assert np.array_equal(steps[~under], want_steps[~under]), "%s: step counts" % what


def test_recode_batch_independent():
    """C2 works on each input by itself: a code gives the same output and step count alone and in a batch."""
    c, fo = 1 / 40, 10
    n = np.array([0, 1, 2, 3, 5, 27, 28, 77, 255, 256, 333, 1000, 4095, 65535], dtype=np.int64)
    y, steps = unpack_iters(recode_exp(n, c, fo, return_iters=True), n.shape, "recode_exp batch")
    for j, v in enumerate(n):
        y1, s1 = unpack_iters(recode_exp(np.array([v], dtype=np.int64), c, fo, return_iters=True), (1,), "single")
        assert y1[0] == y[j] and s1[0] == steps[j], "n=%d: alone (%d, %d), in the batch (%d, %d)" % (
            v, y1[0], s1[0], y[j], steps[j])


# ---------------------------------------------------------------------------------------------------
# Property 9: bit-exactness of C3 (bitprod_exp with csd_terms and tail_bits)
# ---------------------------------------------------------------------------------------------------

BITPROD_FO_GUARD = [(4, 3), (8, 3), (12, 3), (16, 3), (6, 1), (10, 5), (2, 2), (14, 0)]


@pytest.mark.parametrize("c", C_ALL, ids=C_ALL_IDS)
def test_bitprod_bit_exact_csd_terms(c):
    """C3 step 1: every constant replaced by spt_approx(K_k, t), t = 1 ... 5 and 8; no tail."""
    for fo, guard in BITPROD_FO_GUARD:
        n = bitexact_inputs(fo, c, seed=fo + 50 * guard)
        for t in (1, 2, 3, 4, 5, 8):
            want, raw = spec_bitprod(n, c, fo, guard, csd_terms=t)
            what = "bitprod_exp(Fo=%d, guard=%d, c=%g, csd_terms=%d)" % (fo, guard, c, t)
            check_no_near_tie(raw, what)
            assert_bit_exact(bitprod_exp(n, c, fo, guard=guard, csd_terms=t), want, n, what)


def test_bitprod_csd_settings_all_differ():
    """At Fo = 16 the settings csd_terms = 1 ... 5 and None give six different outputs for every c (five for
    c = 1.7, which has only three constants above 1 LSB), so the test above does check the number of terms."""
    for c in C_ALL:
        n = bitexact_inputs(16, c, seed=16 + 50 * 3)
        outs = [spec_bitprod(n, c, 16, 3, csd_terms=t)[0].tobytes() for t in (1, 2, 3, 4, 5, None)]
        assert len(set(outs)) >= (5 if c == 1.7 else 6), "c=%g" % c


TAIL_SETTINGS = [(1, 16), (2, 16), (3, 16), (4, 16), (6, 16), (9, 16), (3, 8), (5, 20), (2, 1), (4, 4)]


@pytest.mark.parametrize("c", C_ALL, ids=C_ALL_IDS)
def test_bitprod_bit_exact_tail_bits(c):
    """C3 step 3: the lowest tail_bits bits applied last as 1 - z, with several const_frac; exact constants."""
    for fo, guard in BITPROD_FO_GUARD:
        n = bitexact_inputs(fo, c, seed=fo + 70 * guard)
        for tb, P in TAIL_SETTINGS:
            want, raw = spec_bitprod(n, c, fo, guard, tail_bits=tb, const_frac=P)
            what = "bitprod_exp(Fo=%d, guard=%d, c=%g, tail_bits=%d, const_frac=%d)" % (fo, guard, c, tb, P)
            check_no_near_tie(raw, what)
            assert_bit_exact(bitprod_exp(n, c, fo, guard=guard, tail_bits=tb, const_frac=P), want, n, what)


BITPROD_SETTINGS = [
    # (fo, guard, c, csd_terms, tail_bits, const_frac)
    (8, 3, 2.0 ** -8, 3, 4, 16), (12, 3, 2.0 ** -12, 4, 6, 16), (12, 3, 2.0 ** -12, 2, 3, 8),
    (8, 3, 1 / 40, 1, 1, 16), (10, 2, 1 / 20, 2, 2, 12), (16, 3, 0.0037, 5, 5, 16), (16, 4, 3 / 2 ** 8, 4, 3, 20),
    (6, 5, 0.0371, 3, 2, 4), (14, 1, 1 / 32, 5, 4, 16), (9, 0, 0.25 / 2 ** 8, 2, 5, 16), (5, 3, 0.2, 1, 1, 16),
    (16, 3, 0.25 / 2 ** 4, 3, 2, 1), (11, 6, 1 / 16, 4, 1, 16), (13, 2, 0.9, 5, 1, 8), (7, 3, 1.7, 2, 2, 16),
    (16, 3, 1 / 40, 1, 3, 16), (16, 3, 1 / 40, 2, 3, 16), (16, 3, 1 / 40, 3, 3, 16), (16, 3, 1 / 40, 4, 3, 16),
    (16, 3, 1 / 40, 5, 3, 16),
]


@pytest.mark.parametrize("fo,guard,c,csd_terms,tail_bits,const_frac", BITPROD_SETTINGS)
def test_bitprod_bit_exact_csd_and_tail(fo, guard, c, csd_terms, tail_bits, const_frac):
    """C3 with csd_terms and tail_bits together, several guard and const_frac (keywords and positional)."""
    n = bitexact_inputs(fo, c, seed=fo * 17 + guard)
    want, raw = spec_bitprod(n, c, fo, guard, csd_terms, tail_bits, const_frac)
    what = "bitprod_exp(Fo=%d, guard=%d, c=%g, csd_terms=%d, tail_bits=%d, const_frac=%d)" % (
        fo, guard, c, csd_terms, tail_bits, const_frac)
    check_no_near_tie(raw, what)
    got = bitprod_exp(n, c, fo, guard=guard, csd_terms=csd_terms, tail_bits=tail_bits, const_frac=const_frac)
    assert_bit_exact(got, want, n, what)
    assert_bit_exact(bitprod_exp(n, c, fo, guard, csd_terms, tail_bits, const_frac), want, n, what + " positional")


@pytest.mark.parametrize("b", [1, 2, 5, 9, 13, 20])
def test_bitprod_number_of_input_bits(b):
    """C3 steps 1-3 with b = 1 ... 20 input bits (b is the bit length of the largest n of the call), and
    tail_bits below, equal to and above b (then no constant is used and the whole input is the tail)."""
    rng = np.random.default_rng(b)
    if b <= 11:
        n = np.arange(0, 2 ** b, dtype=np.int64)
    else:
        n = np.unique(np.concatenate([np.arange(0, 600), rng.integers(0, 2 ** b, size=1500), [2 ** b - 1]]))
    settings = [dict(csd_terms=2), dict(tail_bits=1), dict(tail_bits=b), dict(tail_bits=b + 3),
                dict(csd_terms=3, tail_bits=2), dict(csd_terms=1, tail_bits=max(b - 1, 1))]
    for c, fo in ((2.0 ** -12, 12), (0.0037, 9), (1 / 40, 16)):
        for kw in settings:
            want, raw = spec_bitprod(n, c, fo, **kw)
            what = "bitprod_exp(b=%d, Fo=%d, c=%g, %s)" % (b, fo, c, kw_text(kw))
            check_no_near_tie(raw, what)
            assert_bit_exact(bitprod_exp(n, c, fo, **kw), want, n, what)


BITPROD_EDGE = [
    dict(guard=0, csd_terms=2), dict(guard=0, tail_bits=3), dict(tail_bits=3, const_frac=0),
    dict(guard=0, tail_bits=2, const_frac=0, csd_terms=1), dict(tail_bits=16), dict(tail_bits=17, csd_terms=1),
    dict(guard=7, csd_terms=5, tail_bits=4, const_frac=20),
]


@pytest.mark.parametrize("kw", BITPROD_EDGE, ids=kw_text)
def test_bitprod_edge_parameters_bit_exact(kw):
    """C3 with guard = 0, const_frac = 0 (rounding shifts by 0), and the whole input in the tail."""
    for fo in (1, 2, 4, 8, 12, 16):
        for c in (1 / 40, 1 / 20, 3 / 2 ** 8, 0.0037, 0.0371, 0.2, 0.9):
            n = bitexact_inputs(fo, c, seed=fo + 9, dense=200, spread=300, extra=60)
            want, raw = spec_bitprod(n, c, fo, **kw)
            what = "bitprod_exp(Fo=%d, c=%g, %s)" % (fo, c, kw_text(kw))
            check_no_near_tie(raw, what)
            assert_bit_exact(bitprod_exp(n, c, fo, **kw), want, n, what)


def test_bitprod_negative_tail_factor_gives_zero():
    """C3 steps 3-4: where z = (n mod 2^tb) c is above 1 the factor 1 - z is negative, Y is negative and the
    output is limited to 0."""
    for c, tb, fo in ((0.2, 4, 10), (0.9, 2, 8), (1.7, 1, 12), (1 / 16, 6, 16)):
        n = np.arange(0, 4096, dtype=np.int64)
        want, raw = spec_bitprod(n, c, fo, tail_bits=tb)
        what = "bitprod_exp(Fo=%d, c=%g, tail_bits=%d)" % (fo, c, tb)
        check_no_near_tie(raw, what)
        negative = (n % 2 ** tb) * c > 1.01
        assert negative.sum() > 100 and not want[negative].any()
        assert_bit_exact(bitprod_exp(n, c, fo, tail_bits=tb), want, n, what)


def test_bitprod_tail_constant_round_half_up_on_tie():
    """Ct = round(c 2^(W+P)) when c 2^(W+P) is exactly k + 1/2 with k even: floor(v + 1/2) gives k + 1."""
    for fo, guard, P, tb in [(8, 3, 0, 6), (6, 3, 2, 6), (10, 2, 1, 7)]:
        W = fo + guard
        k = int(0.004 * 2 ** (W + P)) // 2 * 2  # even
        c = (k + 0.5) / 2 ** (W + P)
        assert c * 2.0 ** (W + P) == k + 0.5
        n = np.arange(0, 2 * n_top(fo, c) + 1, dtype=np.int64)
        want, raw = spec_bitprod(n, c, fo, guard, tail_bits=tb, const_frac=P)
        check_no_near_tie(raw, "tie case", skip=("Ct",))
        other, _ = spec_bitprod(n, c, fo, guard, tail_bits=tb, const_frac=P, round_c=rhe)
        assert not np.array_equal(want, other)  # the case does tell the two rounding rules apart
        what = "bitprod_exp(Fo=%d, guard=%d, tail_bits=%d, const_frac=%d, c=%r)" % (fo, guard, tb, P, c)
        got = bitprod_exp(n, c, fo, guard=guard, tail_bits=tb, const_frac=P)
        check_int64_array(got, n.shape, what)
        assert np.array_equal(got, want), "%s, Ct rounded half up: %s [matches round-half-even: %s]" % (
            what, mismatch_report(n, got, want), np.array_equal(got, other))


def test_bitprod_batch_independent_with_csd_and_tail():
    """C3: b comes from the largest n of the call, but the bits above it are 0, so a code's output must not
    depend on the other codes of the call; an all-zero call gives 2^Fo."""
    c, fo = 1 / 40, 10
    n = np.array([0, 1, 2, 3, 5, 77, 255, 256, 1000, 4095, 65535], dtype=np.int64)
    for kw in (dict(csd_terms=2), dict(tail_bits=3), dict(csd_terms=3, tail_bits=2, const_frac=8)):
        batch = bitprod_exp(n, c, fo, **kw)
        single = np.array([bitprod_exp(np.array([v], dtype=np.int64), c, fo, **kw)[0] for v in n])
        assert np.array_equal(batch, single), "bitprod_exp(%s): batch %s, one by one %s" % (kw_text(kw), batch, single)
        z = bitprod_exp(np.zeros(5, dtype=np.int64), c, fo, **kw)
        check_int64_array(z, (5,), "bitprod_exp(zeros, %s)" % kw_text(kw))
        assert np.all(z == 2 ** fo)


# ---------------------------------------------------------------------------------------------------
# Property 9: bit-exactness of B2 (shift_decay_step, shift_decay_trace with "ceil")
# ---------------------------------------------------------------------------------------------------

def step_values():
    rng = np.random.default_rng(2)
    vals = set(range(0, 600))
    for j in range(0, 41):
        vals.update(((1 << j) - 1, 1 << j, (1 << j) + 1))
    vals.update(int(x) for x in rng.integers(0, 2 ** 20, size=250))
    vals.update(int(x) for x in rng.integers(0, 2 ** 40, size=250))
    return sorted(vals)


@pytest.mark.parametrize("rounding", ROUNDINGS)
def test_shift_decay_step_bit_exact(rounding):
    """B2: one step Y - d with d = Y >> k ("floor"), (Y + 2^(k-1)) >> k ("round"), (Y + 2^k - 1) >> k ("ceil"),
    for Y from 0 to 2^40 and k = 1 ... 30."""
    bad = []
    for k in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 16, 20, 30):
        for Y in step_values():
            got, want = mod_step(Y, k, rounding), spec_step(Y, k, rounding)
            if got != want:
                bad.append("shift_decay_step(%d, %d, %r) = %d, spec %d" % (Y, k, rounding, got, want))
    assert not bad, "%d differ: %s" % (len(bad), "; ".join(bad[:8]))


@pytest.mark.parametrize("rounding", ROUNDINGS)
def test_shift_decay_trace_bit_exact(rounding):
    """B2 trace against my own loop for "ceil" (new) and for "floor" and "round" (unchanged), several
    k / Fo / guard, guard = 0 included."""
    for k in (1, 2, 3, 4, 5, 6, 7, 9, 12):
        for fo in (4, 7, 10, 13, 16):
            for g in (0, 1, 2, 3, 6):
                steps = min(math.ceil((fo + 2) * LN2 / -math.log(1.0 - 2.0 ** -k)) + 50 + 2 ** k, 3000)
                want = spec_trace(k, steps, fo, g, rounding)
                got = shift_decay_trace(k=k, steps=steps, fo=fo, guard=g, rounding=rounding)
                assert_bit_exact(got, want, np.arange(steps + 1),
                                 "shift_decay_trace(k=%d, steps=%d, Fo=%d, guard=%d, %s)" % (k, steps, fo, g, rounding))


@pytest.mark.parametrize("rounding", ROUNDINGS)
def test_shift_decay_trace_is_iterated_step(rounding):
    """B2: shift_decay_step is one time step of the trace: the module's trace equals the module's step
    function iterated from 2^W, followed by the rounding shift by g."""
    for k in (1, 3, 5, 8):
        for fo in (4, 9, 16):
            for g in (0, 3, 6):
                steps = 700
                Y = 1 << (fo + g)
                codes = [shr_round(Y, g)]
                for _ in range(steps):
                    Y = mod_step(Y, k, rounding)
                    codes.append(shr_round(Y, g))
                got = shift_decay_trace(k, steps, fo, guard=g, rounding=rounding)
                assert_bit_exact(got, np.array(codes, dtype=np.int64), np.arange(steps + 1),
                                 "shift_decay_trace(k=%d, Fo=%d, guard=%d, %s) against iterated steps" % (k, fo, g, rounding))


def test_shift_decay_trace_ceil_defaults_and_zero_steps():
    """B2 with "ceil": default guard 3; steps = 0 returns only y_0 = 2^Fo; the default rounding is still
    "floor"."""
    for k in (2, 4, 6):
        for fo in (4, 8, 16):
            assert_bit_exact(shift_decay_trace(k, 500, fo, rounding="ceil"), spec_trace(k, 500, fo, 3, "ceil"),
                             np.arange(501), "shift_decay_trace(%d, 500, %d, rounding=ceil)" % (k, fo))
            assert_bit_exact(shift_decay_trace(k, 500, fo), spec_trace(k, 500, fo, 3, "floor"),
                             np.arange(501), "shift_decay_trace(%d, 500, %d)" % (k, fo))
            y = shift_decay_trace(k, 0, fo, rounding="ceil")
            check_int64_array(y, (1,), "shift_decay_trace(steps=0, ceil)")
            assert y[0] == 2 ** fo


# ---------------------------------------------------------------------------------------------------
# Argument handling (property 1, second sentence; as batch 1, section 3.6)
# ---------------------------------------------------------------------------------------------------

def test_signature_recode_exp():
    """recode_exp(n, c, fo, guard=3, stop_bits=None, max_iters=None, const_frac=16, return_iters=False)."""
    n = np.arange(0, 400, dtype=np.int64)
    c, fo = 1 / 20, 8
    kw = recode_exp(n=n, c=c, fo=fo, guard=3, stop_bits=None, max_iters=None, const_frac=16, return_iters=False)
    pos = recode_exp(n, c, fo, 3, None, None, 16, False)
    dflt = recode_exp(n, c, fo)
    explicit = recode_exp(n, c, fo, stop_bits=fo + 1, max_iters=fo + 3 + 2)  # the documented default values
    for y in (kw, pos, dflt, explicit):
        check_int64_array(y, n.shape, "recode_exp")
        assert np.array_equal(y, kw)
    assert np.array_equal(kw, spec_recode(n, c, fo)[0])
    kw2 = recode_exp(n=n, c=c, fo=fo, guard=2, stop_bits=7, max_iters=3, const_frac=8, return_iters=True)
    pos2 = recode_exp(n, c, fo, 2, 7, 3, 8, True)
    y_kw, s_kw = unpack_iters(kw2, n.shape, "recode_exp keywords")
    y_pos, s_pos = unpack_iters(pos2, n.shape, "recode_exp positional")
    want = spec_recode(n, c, fo, 2, 7, 3, 8)
    assert np.array_equal(y_kw, y_pos) and np.array_equal(s_kw, s_pos)
    assert np.array_equal(y_kw, want[0]) and np.array_equal(s_kw[~want[2]], want[1][~want[2]])


def test_recode_return_iters_gives_two_int64_arrays():
    """[A3] Property 1 and C2 step 5: return_iters=True returns the tuple (y, steps), both int64 arrays with
    the shape of n; return_iters=False (the default) returns y alone, the same codes."""
    n = np.arange(0, 600, dtype=np.int64).reshape(20, 30)
    res = recode_exp(n, 1 / 20, 9, return_iters=True)
    assert isinstance(res, tuple) and len(res) == 2, "returned %s" % type(res).__name__
    y, steps = res
    check_int64_array(y, n.shape, "recode_exp y")
    check_int64_array(steps, n.shape, "recode_exp steps")
    for plain in (recode_exp(n, 1 / 20, 9), recode_exp(n, 1 / 20, 9, return_iters=False)):
        check_int64_array(plain, n.shape, "recode_exp without return_iters")
        assert np.array_equal(plain, y)


def test_signature_bitprod_exp():
    """bitprod_exp(n, c, fo, guard=3, csd_terms=None, tail_bits=0, const_frac=16)."""
    n = np.arange(0, 400, dtype=np.int64)
    c, fo = 1 / 20, 8
    kw = bitprod_exp(n=n, c=c, fo=fo, guard=3, csd_terms=None, tail_bits=0, const_frac=16)
    for y in (kw, bitprod_exp(n, c, fo, 3, None, 0, 16), bitprod_exp(n, c, fo)):
        check_int64_array(y, n.shape, "bitprod_exp")
        assert np.array_equal(y, kw)
    kw2 = bitprod_exp(n=n, c=c, fo=fo, guard=2, csd_terms=3, tail_bits=2, const_frac=8)
    pos2 = bitprod_exp(n, c, fo, 2, 3, 2, 8)
    assert np.array_equal(kw2, pos2)
    assert np.array_equal(kw2, spec_bitprod(n, c, fo, 2, 3, 2, 8)[0])
    # const_frac = 16 is the default of the tail constant
    assert np.array_equal(bitprod_exp(n, c, fo, tail_bits=3), bitprod_exp(n, c, fo, tail_bits=3, const_frac=16))
    assert np.array_equal(bitprod_exp(n, c, fo, tail_bits=3), spec_bitprod(n, c, fo, tail_bits=3)[0])


def test_signature_spt_approx():
    """spt_approx(v, t): positional and keyword arguments."""
    for v, t in ((0, 1), (1, 1), (45, 2), (1000, 3), (123457, 4), (123457, None)):
        a = as_int(spt_approx(v, t), "spt_approx(%d, %s)" % (v, t))
        b = as_int(spt_approx(v=v, t=t), "spt_approx(v=%d, t=%s)" % (v, t))
        assert a == b == spec_spt(v, t)


def test_signature_shift_decay_step_and_trace():
    """shift_decay_step(Y, k, rounding) and shift_decay_trace(k, steps, fo, guard, rounding) with "ceil":
    positional and keyword arguments."""
    for rounding in ROUNDINGS:
        for Y, k in ((0, 3), (1, 1), (1000, 4), (65536, 5), (99999, 7)):
            a = as_int(shift_decay_step(Y, k, rounding), "shift_decay_step")
            b = as_int(shift_decay_step(Y=Y, k=k, rounding=rounding), "shift_decay_step keywords")
            assert a == b == spec_step(Y, k, rounding)
    kw = shift_decay_trace(k=5, steps=200, fo=8, guard=2, rounding="ceil")
    pos = shift_decay_trace(5, 200, 8, 2, "ceil")
    check_int64_array(kw, (201,), "shift_decay_trace")
    assert np.array_equal(kw, pos) and np.array_equal(kw, spec_trace(5, 200, 8, 2, "ceil"))


@pytest.mark.parametrize("dtype", INT_DTYPES, ids=lambda d: np.dtype(d).name)
def test_integer_dtypes_in_int64_out(dtype):
    """Property 1: every numpy integer dtype is accepted for n; the result is int64 and equals the spec result."""
    hi = min(int(np.iinfo(dtype).max), 500)
    n64 = np.arange(0, hi + 1, dtype=np.int64)
    n = n64.astype(dtype)
    c, fo = 1 / 16, 10
    name = np.dtype(dtype).name
    want_y, want_steps, under, _ = spec_recode(n64, c, fo)
    check_recode(recode_exp(n, c, fo, return_iters=True), n64, want_y, want_steps, under,
                 "recode_exp(%s input)" % name)
    assert_bit_exact(recode_exp(n, c, fo), want_y, n64, "recode_exp(%s input)" % name)
    for kw in (dict(csd_terms=3), dict(tail_bits=3), dict(csd_terms=2, tail_bits=5, const_frac=12), {}):
        want = spec_bitprod(n64, c, fo, **kw)[0]
        assert_bit_exact(bitprod_exp(n, c, fo, **kw), want, n64, "bitprod_exp(%s input, %s)" % (name, kw_text(kw)))


# functions at a mix of default and non-default settings, and the spec result for a flat int64 input
SHAPE_FUNCS = {
    "recode_exp": (lambda v: recode_exp(v, 1 / 20, 9), lambda v: spec_recode(v, 1 / 20, 9)[0]),
    "recode_exp settings": (lambda v: recode_exp(v, 1 / 20, 9, guard=2, stop_bits=8, max_iters=4, const_frac=8),
                            lambda v: spec_recode(v, 1 / 20, 9, 2, 8, 4, 8)[0]),
    # c = 1/128: no code up to 499 has q > Fo + 1, so the step counts do not depend on reading [A1]
    "recode_exp return_iters y": (lambda v: recode_exp(v, 1 / 128, 9, return_iters=True)[0],
                                  lambda v: spec_recode(v, 1 / 128, 9)[0]),
    "recode_exp return_iters steps": (lambda v: recode_exp(v, 1 / 128, 9, return_iters=True)[1],
                                      lambda v: spec_recode(v, 1 / 128, 9)[1]),
    "bitprod_exp csd_terms": (lambda v: bitprod_exp(v, 1 / 20, 9, csd_terms=3),
                              lambda v: spec_bitprod(v, 1 / 20, 9, csd_terms=3)[0]),
    "bitprod_exp tail_bits": (lambda v: bitprod_exp(v, 1 / 20, 9, tail_bits=2),
                              lambda v: spec_bitprod(v, 1 / 20, 9, tail_bits=2)[0]),
    "bitprod_exp csd_terms tail_bits": (lambda v: bitprod_exp(v, 1 / 20, 9, guard=2, csd_terms=2, tail_bits=3, const_frac=12),
                                        lambda v: spec_bitprod(v, 1 / 20, 9, 2, 2, 3, 12)[0]),
}


@pytest.mark.parametrize("name", list(SHAPE_FUNCS))
def test_any_shape_same_shape_out(name):
    """Property 1: n of any shape (also transposed and strided views) gives an int64 array of the same shape,
    element by element equal to the spec result for the flattened input.  (Codes up to 499: q <= Fo + 1.)"""
    f, spec = SHAPE_FUNCS[name]
    rng = np.random.default_rng(5)
    base = rng.integers(0, 500, size=(4, 6))
    cases = {
        "(1,)": base[0, :1], "(7,)": rng.integers(0, 500, size=7), "(3,4)": base[:3, :4],
        "(2,3,4)": rng.integers(0, 500, size=(2, 3, 4)), "(4,1)": base[:, :1], "(1,1,5)": rng.integers(0, 500, size=(1, 1, 5)),
        "transposed (6,4)": base.T, "strided (4,3)": base[:, ::2], "reversed (4,6)": base[::-1],
    }
    for label, n in cases.items():
        got = f(n)
        check_int64_array(got, n.shape, "%s(%s)" % (name, label))
        flat = np.ascontiguousarray(n).ravel()
        want = spec(flat)
        assert np.array_equal(got.ravel(), want), "%s(%s): %s" % (name, label, mismatch_report(flat, got.ravel(), want))


@pytest.mark.parametrize("name", list(SHAPE_FUNCS))
def test_empty_input_gives_empty_output(name):
    """Property 1: an empty n gives an empty int64 array of the same shape (bitprod_exp included, where the
    largest n of the call does not exist; recode_exp with return_iters gives two empty arrays)."""
    f, _ = SHAPE_FUNCS[name]
    for n in (np.array([], dtype=np.int64), np.zeros((0, 3), dtype=np.int64), np.array([], dtype=np.uint16)):
        check_int64_array(f(n), n.shape, "%s(empty, shape %s, %s)" % (name, n.shape, n.dtype))


@pytest.mark.parametrize("name", list(SHAPE_FUNCS))
def test_zero_dim_input(name):
    """[A6] Property 1, any shape includes the 0-d array (shape ()): the result is a 0-d int64 array (not a
    numpy scalar), as batch 1 section 3.6 says."""
    f, _ = SHAPE_FUNCS[name]
    for v in (0, 37, 450):
        got = f(np.array(v, dtype=np.int64))
        check_int64_array(got, (), "%s(0-d array %d)" % (name, v))
        assert int(got) == int(f(np.array([v], dtype=np.int64))[0])


@pytest.mark.parametrize("dtype", INT_DTYPES, ids=lambda d: np.dtype(d).name)
def test_shift_decay_trace_ceil_numpy_scalars(dtype):
    """Batch 1, 3.6: B2 takes Python or numpy integer scalars (k, steps, fo, guard of any integer type), also
    with "ceil"."""
    for k, steps, fo, g in [(1, 30, 4, 0), (4, 100, 8, 3), (6, 120, 16, 5)]:
        got = shift_decay_trace(dtype(k), dtype(steps), dtype(fo), guard=dtype(g), rounding="ceil")
        assert_bit_exact(got, spec_trace(k, steps, fo, g, "ceil"), np.arange(steps + 1),
                         "shift_decay_trace(%s scalars k=%d steps=%d fo=%d guard=%d, ceil)"
                         % (np.dtype(dtype).name, k, steps, fo, g))


@pytest.mark.parametrize("dtype", INT_DTYPES, ids=lambda d: np.dtype(d).name)
def test_shift_decay_step_numpy_scalars(dtype):
    """[A4] Batch 1, 3.6: B2 takes Python or numpy integer scalars; here Y and k of shift_decay_step.  The
    values 100 ... 127 with k = 3 leave an 8-bit type when 2^k - 1 is added without widening."""
    for rounding in ROUNDINGS:
        for Y, k in ((0, 1), (1, 1), (7, 3), (100, 3), (121, 3), (127, 3), (127, 6), (90, 2)):
            got = as_int(shift_decay_step(dtype(Y), dtype(k), rounding),
                         "shift_decay_step(%s(%d), %s(%d), %r)" % (np.dtype(dtype).name, Y, np.dtype(dtype).name, k, rounding))
            assert got == spec_step(Y, k, rounding), "shift_decay_step(%s(%d), %d, %r) = %d, spec %d" % (
                np.dtype(dtype).name, Y, k, rounding, got, spec_step(Y, k, rounding))
