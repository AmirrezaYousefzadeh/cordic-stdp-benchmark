#!/usr/bin/env python3
"""Generator of the batch-1 exponential units (specs/rtl_units.md draft 1, arithmetic in specs/exp_units.md draft 3).

Writes
  rtl/gen/<unit>_<cfg>.v      one plain Verilog-2005 module per unit and configuration (module name = file name)
  tb/vec/<unit>_<cfg>.hex     test vectors computed by the golden model (model/exp_units.py)
  rtl/gen/manifest.json       one entry per module (interface, latency, widths, flip-flop count), read by
                              tb/run_sims.py and rtl/synth_probe.py

Every constant of a unit comes from a function of model/exp_units.py: cordic_constants, bitprod_constants,
pow2_table, lut_exp, shift_decay_trace, and the model's own rounding helper _rnd for B4's Cu, which pow2_exp computes
inline (there is no pow2 constants function). Default parameters (guard, const_frac) are read from the model's
function signatures. Each unit must be bit-exact on its input set (input_set): for R1 the whole bus n = 0 .. 2^NB - 1
(it contains the spec's domain 0 .. ceil((Fo+2) ln2 / c); a saturating time-difference counter can present any code),
for R2 the spec's domain 0 .. 256 (codes 257 .. 511 cannot occur and are left unspecified). Internal word widths are
the exact ranges of every intermediate value over that set, found by an exhaustive integer shadow of the model's
recurrence; each shadow is asserted equal to the model's output before its ranges are used. The vectors are
exhaustive over the same set.

Run (light, a few seconds): .venv/bin/python -I rtl/gen_units.py

Two unit sets (option --set):
  batch1  (default) the batch-1 set above, into rtl/gen and tb/vec, exactly as before.
  final   the unit set of the paper, into rtl/gen2 and tb/vec2 (--gen-dir / --vec-dir change the directories).
          Roles, input domains and every unit setting come from model/sizing.py (r1: c = 1/32; r2: c = 0.25/256;
          r3: c = 2^-F, x in [0, 8)). New unit kinds: recode_iter (C2, angle-recoding CORDIC, data-dependent
          latency), bitprod_unrolled with shift-and-add constants (csd_terms) or with a first-order tail
          (tail_bits), shiftdecay with rounding "ceil", and tracemul (the multiplier that applies an exponential
          code to a stored trace; golden model model/trace_mul.py). The manifest of this set also carries the model
          call of every module (model_module, model_fn, model_kwargs), the output bus width YB and probe_only.
"""
import argparse
import csv
import re
import hashlib
import inspect
import json
import math
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import numpy as np  # noqa: E402

from model import exp_units as M  # noqa: E402
from model import sizing as S  # noqa: E402
from model import trace_mul as TM  # noqa: E402

GEN_DIR = os.path.join(ROOT, "rtl", "gen")
VEC_DIR = os.path.join(ROOT, "tb", "vec")
SET = "batch1"            # "batch1" or "final" (set by main from --set)
MODEL_FILE = os.path.join(ROOT, "model", "exp_units.py")
SIZING_CSV = os.path.join(ROOT, "results", "units", "sizing.csv")

# Batch-1 configurations (specs/rtl_units.md section 3)
ROLES = {
    "r1": dict(c=1 / 40, text="R1 timing kernel, c = dt/tau = 0.5 ms / 20 ms = 1/40",
               sizing_case="R1 tau=40 steps (dt 0.5 ms)"),
    "r2": dict(c=0.25 / 256, text="R2 weight dependence, c = beta/2^8 = 0.25/256 (Wu 2021)",
               sizing_case="R2 beta=0.25, 8-bit w (Wu 2021)"),
}
FOS = (4, 6, 8, 10, 12)
B2_K = 5                  # B2: k = 5, guard = k - 1 = 4, R1 only
B2_ROUNDING = "round"     # guard = k - 1 is the requirement for max |err| <= 1 with rounding="round" (exp_units.md 3.5)


def model_default(fn, name):
    return inspect.signature(fn).parameters[name].default


C1_GUARD_DEFAULT = model_default(M.cordic_exp, "guard")
C1_CONST_FRAC = model_default(M.cordic_exp, "const_frac")
B4_GUARD = model_default(M.pow2_exp, "guard")
B4_CONST_FRAC = model_default(M.pow2_exp, "const_frac")
C2_CONST_FRAC = model_default(M.recode_exp, "const_frac")
B3_CONST_FRAC = model_default(M.bitprod_exp, "const_frac")


def role_c(role, fo):
    """The constant c of a role: batch 1 from ROLES above, the final set from model/sizing.py."""
    return S.role_c(role, fo) if SET == "final" else ROLES[role]["c"]


def role_text(role, fo):
    if SET == "final":
        return "%s; c = %r (model/sizing.py)" % (S.ROLES[role]["text"], S.role_c(role, fo))
    return ROLES[role]["text"]


# ----------------------------------------------------------------------------------------------------------------
# small helpers
# ----------------------------------------------------------------------------------------------------------------

def bl(x):
    """Bit length of a non-negative integer, at least 1."""
    return max(1, int(x).bit_length())


def sbits(lo, hi):
    """Width of a two's complement word that holds every value in [lo, hi]."""
    b = 1
    while not (-(1 << (b - 1)) <= lo and hi < (1 << (b - 1))):
        b += 1
    return b


def lit(w, v):
    """Sized unsigned decimal literal."""
    v = int(v)
    assert 0 <= v < (1 << w), (w, v)
    return "%d'd%d" % (w, v)


def lit2c(w, v):
    """Two's complement bit pattern of a signed value as a sized literal."""
    v = int(v)
    assert -(1 << (w - 1)) <= v < (1 << (w - 1)), (w, v)
    return "%d'd%d" % (w, v % (1 << w))


def zext(expr, w_from, w_to):
    assert w_to >= w_from, (expr, w_from, w_to)
    return expr if w_to == w_from else "{%d'd0, %s}" % (w_to - w_from, expr)


def sext(sig, w_from, w_to):
    """Sign extension of a plain signal name (its MSB is replicated)."""
    assert w_to >= w_from
    return sig if w_to == w_from else "{{%d{%s[%d]}}, %s}" % (w_to - w_from, sig, w_from - 1, sig)


CSD_FORM = "terms"        # how a shift-and-add constant is written: "terms" (shifted additions) or "mul" (Y * K)


def shl_fixed(sig, w, e, wt):
    """sig << e for a constant e as a concatenation of exactly wt bits (sig has w bits)."""
    assert w + e <= wt, (sig, w, e, wt)
    hi = wt - w - e
    return "{%s%s%s}" % ("%d'd0, " % hi if hi else "", sig, ", %d'd0" % e if e else "")


def shr_fixed(sig, w, s):
    """sig >> s (logical) for a constant s, as a part select, result zero-extended to w bits."""
    if s == 0:
        return sig
    if s >= w:
        return lit(w, 0)
    return "{%d'd0, %s[%d:%d]}" % (s, sig, w - 1, s)


def domain_max(role, fo):
    """Largest input of the spec's input domain (specs/rtl_units.md 1; final set: model/sizing.py domain)."""
    if SET == "final":
        return int(S.domain(role, fo).max())
    if role == "r1":
        return math.ceil((fo + 2) * math.log(2) / ROLES[role]["c"])
    return 256


def input_set(role, fo):
    """The inputs a unit must get right, bit-exact. R1: the whole bus 0 .. 2^NB - 1 (a saturating time-difference
    counter can present any code; the model gives 0 beyond the domain). R2: the spec's domain 0 .. 256 (weight codes w
    and w_max - w); codes 257 .. 2^NB - 1 cannot occur, so their outputs are unspecified and no unit spends logic on
    them. Returns (n array, NB, largest input of the spec's domain)."""
    nmax = domain_max(role, fo)
    NB = nmax.bit_length()
    top = (1 << NB) - 1 if role in ("r1", "r3") else nmax      # r3 (final set): the domain is the whole bus
    return np.arange(top + 1, dtype=np.int64), NB, nmax


def scope_line(role, n, nmax):
    if role == "r3":
        return ("Bit-exact with the model for every n = 0 .. %d (the whole bus, which is the role's domain "
                "x = n 2^-F in [0, 8))." % int(n.max()))
    if role == "r1":
        return ("Bit-exact with the model for every n = 0 .. %d (the whole bus; the spec's domain is 0 .. %d, beyond it "
                "y = 0)." % (int(n.max()), nmax))
    return ("Bit-exact with the model for n = 0 .. %d (the spec's domain: weight codes); n = %d .. %d cannot occur "
            "and gives unspecified outputs." % (nmax, nmax + 1, (1 << nmax.bit_length()) - 1))


class V:
    """Collects Verilog lines."""

    def __init__(self):
        self.lines = []

    def __call__(self, s=""):
        self.lines.append(s)

    def text(self):
        return "\n".join(self.lines) + "\n"


def header(v, name, title, cfg_lines, iface_lines, const_lines):
    v("// %s.v: %s" % (name, title))
    v("// Generated by rtl/gen_units.py from model/exp_units.py (sha256 %s). Do not edit by hand." % MODEL_SHA[:16])
    v("// Plain Verilog-2005; no latches, no clock gating; reset rst_n is active low and synchronous.")
    v("//")
    for s in cfg_lines:
        v("// " + s)
    v("//")
    for s in iface_lines:
        v("// " + s)
    if const_lines:
        v("//")
        for s in const_lines:
            v("// " + s)
    v("")


def ports_pipe(v, name, NB, fo, yb=None):
    v("module %s (" % name)
    v("  input  wire        clk,")
    v("  input  wire        rst_n,")
    v("  input  wire        in_valid,")
    v("  input  wire [%d:0]  n," % (NB - 1))
    v("  output reg         out_valid,")
    v("  output reg  [%d:0]  y" % (fo if yb is None else yb - 1))
    v(");")


def ports_iter(v, name, NB, fo):
    v("module %s (" % name)
    v("  input  wire        clk,")
    v("  input  wire        rst_n,")
    v("  input  wire        start,")
    v("  input  wire [%d:0]  n," % (NB - 1))
    v("  output reg         busy,")
    v("  output reg         done,")
    v("  output wire [%d:0]  y" % fo)
    v(");")


def input_stage(v, NB):
    """Input register of the unrolled forms: n_r and v_r, then the output valid."""
    v("  // input register (loaded when in_valid) and the valid pipeline")
    v("  reg         v_r;")
    v("  reg  [%d:0]  n_r;" % (NB - 1))
    v("  always @(posedge clk) begin")
    v("    if (!rst_n) begin")
    v("      v_r       <= 1'b0;")
    v("      out_valid <= 1'b0;")
    v("    end else begin")
    v("      v_r       <= in_valid;")
    v("      out_valid <= v_r;")
    v("    end")
    v("  end")
    v("  always @(posedge clk) begin")
    v("    if (in_valid) n_r <= n;")
    v("  end")
    v("")


def output_reg(v, fo, en="v_r"):
    v("  // output register (loaded when a result is valid, held otherwise)")
    v("  always @(posedge clk) begin")
    v("    if (%s) y <= y_c;" % en)
    v("  end")


def iter_control(v, CNW, last_value):
    """busy/done control shared by the iterative forms. start is accepted only when busy = 0."""
    v("  // control: start is accepted when busy = 0; busy covers the iterations; done pulses for one cycle")
    v("  wire last = (cnt == %s);" % lit(CNW, last_value))
    v("  always @(posedge clk) begin")
    v("    if (!rst_n) begin")
    v("      busy <= 1'b0;")
    v("      done <= 1'b0;")
    v("    end else begin")
    v("      done <= busy & last;")
    v("      if (!busy) busy <= start;")
    v("      else if (last) busy <= 1'b0;")
    v("    end")
    v("  end")
    v("")


def select_chain(v, sel, SELW, out, OW, values):
    """out = values[sel] as a chain of conditional assignments (the last value also covers sel >= len(values))."""
    v("  assign %s =" % out)
    for j, val in enumerate(values[:-1]):
        v("    (%s == %s) ? %s :" % (sel, lit(SELW, j), lit(OW, val)))
    v("    %s;" % lit(OW, values[-1]))


def round_out(v, ysig, YW, qsig, QW, qcap, under, g, fo, clamp):
    """y_c = 0 on underflow, else min(2^fo, ((({Y,0} >> (q+g)) + 1) >> 1)), which equals the model's
    round shift (Y + 2^(q+g-1)) >> (q+g) (and Y itself for q+g = 0). qsig = None: q is always 0."""
    parts = ["round shift by %s (y = ((({Y,0} >> s) + 1) >> 1))" % ("q + g" if qsig else "g")] if (qsig or g) else \
        ["no shift (g = 0)"]
    if clamp:
        parts.append("clamp to 2^Fo")
    if under:
        parts.append("0 on underflow")
    v("  // output: " + ", ".join(parts))
    if qsig is None and g == 0:
        yr, TW = ysig, YW
    else:
        TW = YW + 1 - g
        v("  wire [%d:0] o_yx = {%s, 1'b0};" % (YW, ysig))
        if qsig is None:
            v("  wire [%d:0] o_t = o_yx[%d:%d];" % (TW - 1, YW, g))
        else:
            v("  reg  [%d:0] o_t;" % (TW - 1))
            v("  always @(*) begin")
            v("    case (%s)" % qsig)
            for qv in range(qcap + 1):
                s = qv + g
                if s > YW:
                    expr = lit(TW, 0)
                elif qv == 0:
                    expr = "o_yx[%d:%d]" % (YW, s)
                else:
                    expr = "{%d'd0, o_yx[%d:%d]}" % (qv, YW, s)
                v("      %s: o_t = %s;" % (lit(QW, qv), expr))
            v("      default: o_t = %s;" % lit(TW, 0))
            v("    endcase")
            v("  end")
        v("  wire [%d:0] o_tp1 = {1'b0, o_t} + %s;" % (TW, lit(TW + 1, 1)))
        v("  wire [%d:0] o_yr  = o_tp1[%d:1];" % (TW - 1, TW))
        yr = "o_yr"
    # bring the rounded value to fo+1 bits (clamp only where the exhaustive analysis says it is needed)
    if TW < fo + 1:
        yfit = zext(yr, TW, fo + 1)
    elif clamp:
        yfit = "((%s > %s) ? %s : %s[%d:0])" % (yr, lit(TW, 1 << fo), lit(fo + 1, 1 << fo), yr, fo)
    elif TW == fo + 1:
        yfit = yr
    else:
        yfit = "%s[%d:0]" % (yr, fo)
    if under is None:
        v("  wire [%d:0] y_c = %s;" % (fo, yfit))
    else:
        v("  wire [%d:0] y_c = %s ? %s : %s;" % (fo, under, lit(fo + 1, 0), yfit))
    v("")


# ----------------------------------------------------------------------------------------------------------------
# exhaustive shadows of the model (ranges of the intermediate values); each asserts equality with the model
# ----------------------------------------------------------------------------------------------------------------

def c1_shadow(c, fo, g, m, n):
    k = M.cordic_constants(c, fo, g, m, C1_CONST_FRAC)
    C, P, L = k["C"], k["P"], k["L"]
    Z = (n * C + (1 << (P - 1))) >> P
    q = Z // L
    r = Z - q * L
    ok = q <= fo + 1                       # not underflow
    Y = np.full(n.shape, k["Y0"], dtype=np.int64)
    z = -r
    Ys, zs = [Y.copy()], [z.copy()]
    for i, a in zip(k["idx"], k["A"]):
        d = np.where(z >= 0, 1, -1).astype(np.int64)
        Y = Y + d * np.right_shift(Y, i)
        z = z - d * a
        Ys.append(Y.copy())
        zs.append(z.copy())
    s = np.where(ok, q + g, 0)
    yr = (np.right_shift(np.left_shift(Y, 1), s) + 1) >> 1     # the RTL's rounding formula
    y = np.where(ok, np.minimum(yr, 1 << fo), 0)
    ym = M.cordic_exp(n, c, fo, guard=g, iters=m, const_frac=C1_CONST_FRAC)
    assert np.array_equal(y, ym), "C1 shadow differs from model"
    return dict(k=k, n=n, Z=Z, q=q, r=r, ok=ok, ym=ym,
                Y_rng=[(int(t[ok].min()), int(t[ok].max())) for t in Ys],
                z_rng=[(int(t[ok].min()), int(t[ok].max())) for t in zs],
                r_max=int(r[ok].max()), yr_max=int(yr[ok].max()))


def b3_shadow(c, fo, g, n, NB, csd_terms=None, tail_bits=0):
    W = fo + g
    assert int(n.max()).bit_length() == NB      # the model's b, the bit length of the largest n of the call
    K = M.bitprod_constants(c, fo, g, NB) if csd_terms is None else M.bitprod_constants(c, fo, g, NB, csd_terms)
    Y = np.full(n.shape, 1 << W, dtype=np.int64)
    Ys = [Y.copy()]
    for kk in range(tail_bits, NB):
        bit = np.right_shift(n, kk) & 1
        Y = np.where(bit == 1, np.right_shift(Y * K[kk], W), Y)
        Ys.append(Y.copy())
    out = dict(K=K, n=n, Y_max=[int(t.max()) for t in Ys])
    if tail_bits:                                # C3 tail: Y <- Y - ((Y T) >> W), T = z with W fraction bits
        P = B3_CONST_FRAC
        Ct = M._rnd(c * 2 ** (W + P))            # bitprod_exp forms Ct inline; the same expression
        T = ((n & ((1 << tail_bits) - 1)) * Ct + (1 << (P - 1))) >> P
        sub = np.right_shift(Y * T, W)
        Y = Y - sub
        assert int(Y.min()) >= 0
        out.update(Ct=Ct, P=P, T_max=int(T.max()), sub_max=int(sub.max()), Yt_max=int(Y.max()))
    yr = (np.right_shift(np.left_shift(Y, 1), g) + 1) >> 1
    if csd_terms is None and not tail_bits:
        ym = M.bitprod_exp(n, c, fo, guard=g)
    else:
        ym = M.bitprod_exp(n, c, fo, guard=g, csd_terms=csd_terms, tail_bits=tail_bits, const_frac=B3_CONST_FRAC)
    assert np.array_equal(np.minimum(yr, 1 << fo), ym), "B3 shadow differs from model"
    out.update(ym=ym, yr_max=int(yr.max()))
    return out


def b3_terms(K, t):
    """The signed powers of two that make spt_approx(K, t), taken from the model's function alone:
    term j = spt_approx(K, j) - spt_approx(K, j - 1). Returns [(sign, exponent), ...] in the greedy order."""
    out = []
    for j in range(1, t + 1):
        d = M.spt_approx(K, j) - M.spt_approx(K, j - 1)
        if d != 0:
            assert abs(d) & (abs(d) - 1) == 0, (K, t, d)
            out.append((1 if d > 0 else -1, abs(d).bit_length() - 1))
    assert sum(sg << e for sg, e in out) == M.spt_approx(K, t)
    return out


def bitlen(a):
    """Bit length of every element of a non-negative integer array."""
    a = np.asarray(a, dtype=np.int64).copy()
    p = np.zeros(a.shape, dtype=np.int64)
    while (a > 0).any():
        p += a > 0
        a >>= 1
    return p


def c2_index(a, W):
    """Index rule of spec C2 step 3 for magnitudes a >= 1: i = W - (p - 1) - b, limited to 1 .. W (p = bit length
    of a, b = the bit below the leading one)."""
    p = bitlen(a)
    b = np.where(p >= 2, np.right_shift(a, np.maximum(p - 2, 0)) & 1, 0)
    return np.clip(W - (p - 1) - b, 1, W)


def c2_shadow(c, fo, g, s, n, max_iters=None):
    """C2 as the RTL computes it: residual in sign-magnitude form (a = |z|, neg = z < 0), stop test |z| < T, at
    most `lim` steps; an input that underflows (q > fo + 1, output 0) makes no step, as in the model (spec
    draft 4). Asserts outputs and step counts equal to recode_exp, then returns the exhaustive ranges."""
    kc = M.recode_constants(fo, g)
    W, L = kc["W"], kc["L"]
    A, Ep, Em = (np.array(kc[x], dtype=np.int64) for x in ("A", "Ep", "Em"))
    P = C2_CONST_FRAC
    C = M._rnd(c * 2 ** (W + P))                 # recode_exp forms C inline; the same expression (= C of C1)
    kc1 = M.cordic_constants(c, fo, g, 1, P)
    assert C == kc1["C"] and L == kc1["L"]
    T = 1 << max(W - s, 0)
    lim = W + 2 if max_iters is None else max_iters
    Z = (n * C + (1 << (P - 1))) >> P
    q = Z // L
    r = Z - q * L
    ok = q <= fo + 1
    a = r.copy()                                 # z = -r: magnitude r, sign minus
    neg = np.ones(n.shape, dtype=bool)
    Y = np.full(n.shape, 1 << W, dtype=np.int64)
    steps = np.zeros(n.shape, dtype=np.int64)
    used_m, used_p = set(), set()
    a_max, y_step_max = int(a[ok].max()), 0
    for _ in range(lim):
        act = (a >= T) & ok
        if not act.any():
            break
        i = c2_index(np.maximum(a, 1), W)
        used_m |= set(i[act & neg].tolist())
        used_p |= set(i[act & ~neg].tolist())
        Yn = np.right_shift(Y * np.where(neg, Em[i], Ep[i]), W)
        d = a - A[i]
        Y = np.where(act, Yn, Y)
        neg = np.where(act & (d < 0), ~neg, neg)
        a = np.where(act, np.abs(d), a)
        steps += act
        y_step_max = max(y_step_max, int(Yn[act].max()))
        a_max = max(a_max, int(a[ok].max()))
    binds = bool((a[ok] >= T).any())             # the step limit ends some input before |z| < T
    sft = np.where(ok, q + g, 0)
    yr = (np.right_shift(np.left_shift(Y, 1), sft) + 1) >> 1
    y = np.where(ok, np.minimum(yr, 1 << fo), 0)
    ym, im = M.recode_exp(n, c, fo, guard=g, stop_bits=s, max_iters=max_iters, const_frac=P, return_iters=True)
    assert np.array_equal(y, ym) and np.array_equal(steps, im), "C2 shadow differs from model"
    # thresholds of the index rule: index(a) <= j  <=>  a >= thr[j] (the rule is non-increasing in a)
    aa = np.arange(1, a_max + 1, dtype=np.int64)
    ia = c2_index(aa, W)
    assert np.all(np.diff(ia) <= 0)
    thr = {j: int(aa[ia <= j].min()) for j in sorted(used_m | used_p)}
    n_under = int(n[~ok].min()) if (~ok).any() else None
    assert n_under is None or bool(np.all(ok == (n < n_under)))      # underflow <=> n >= n_under
    return dict(k=dict(C=C, P=P, L=L, W=W), n=n, ym=ym, im=im, T=T, lim=lim, binds=binds, thr=thr,
                n_under=n_under,
                A=A, Ep=Ep, Em=Em, used_m=sorted(used_m), used_p=sorted(used_p), a_max=a_max,
                y_step_max=y_step_max, yr_max=int(yr[ok].max()))


def b4_cu(c, F, P):
    # pow2_exp computes Cu inline; this is the same expression with the model's own rounding helper
    return M._rnd(c * math.log2(math.e) * 2 ** (F + P))


def b4_shadow(c, fo, g, F, n):
    P = B4_CONST_FRAC
    Cu = b4_cu(c, F, P)
    T = M.pow2_table(fo, g, F, "table")
    U = (n * Cu + (1 << (P - 1))) >> P
    q = U >> F
    f = U & ((1 << F) - 1)
    ok = q <= fo + 1                      # the model's underflow q + g > W + 1, with W = fo + g
    s = np.where(ok, q + g, 0)
    yr = (np.right_shift(np.left_shift(T[f], 1), s) + 1) >> 1
    y = np.where(ok, np.minimum(yr, 1 << fo), 0)
    ym = M.pow2_exp(n, c, fo, guard=g, frac_bits=F, mode="table", const_frac=P)
    assert np.array_equal(y, ym), "B4 shadow differs from model"
    return dict(Cu=Cu, P=P, T=T, n=n, U=U, q=q, ok=ok, ym=ym, yr_max=int(yr[ok].max()))


# ----------------------------------------------------------------------------------------------------------------
# C1 front end: angle Z, range reduction q = floor(Z / L), r = Z - q L, underflow q > fo + 1
# ----------------------------------------------------------------------------------------------------------------

def c1_front(v, nsig, NB, fo, k, nfmax):
    C, P, L = k["C"], k["P"], k["L"]
    half = 1 << (P - 1)
    PW = bl(nfmax * C + half)
    Zmax = (nfmax * C + half) >> P
    ZW = bl(Zmax)
    qmax = Zmax // L
    qcap = min(qmax, fo + 1)
    has_under = qmax >= fo + 2
    RW = bl(L - 1)
    v("  // angle: Z = (n*C + 2^(P-1)) >> P (constant multiplier)")
    v("  wire [%d:0] a_prod = %s * %s;" % (PW - 1, zext(nsig, NB, PW), lit(PW, C)))
    v("  wire [%d:0] a_sum  = a_prod + %s;" % (PW - 1, lit(PW, half)))
    v("  wire [%d:0] Z      = a_sum[%d:%d];" % (ZW - 1, PW - 1, P))
    if qcap == 0:
        assert not has_under and Zmax < L
        v("  // range reduction: Z < L = %d for every input, so q = 0 and r = Z" % L)
        v("  wire [%d:0] r_c = Z;" % (ZW - 1))
        v("")
        return dict(qsig=None, QW=0, qcap=0, under=None, RW=ZW, ZW=ZW, PW=PW, qmax=qmax)
    QW = bl(qcap)
    v("  // range reduction: q = floor(Z / L) by comparison with the multiples of L = %d (q <= %d used; "
      "q > %d is underflow)" % (L, qcap, fo + 1))
    v("  reg  [%d:0] q_c;" % (QW - 1))
    v("  reg  [%d:0] qL_c;" % (ZW - 1))
    v("  always @(*) begin")
    v("    q_c  = %s;" % lit(QW, 0))
    v("    qL_c = %s;" % lit(ZW, 0))
    for j in range(1, qcap + 1):
        v("    if (Z >= %s) begin q_c = %s; qL_c = %s; end" % (lit(ZW, j * L), lit(QW, j), lit(ZW, j * L)))
    v("  end")
    under = None
    if has_under:
        v("  wire under_c = (Z >= %s);   // q > Fo + 1: output 0" % lit(ZW, (fo + 2) * L))
        under = "under_c"
    v("  wire [%d:0] r_full = Z - qL_c;" % (ZW - 1))
    v("  wire [%d:0] r_c    = r_full[%d:0];" % (RW - 1, RW - 1))
    v("")
    return dict(qsig="q_c", QW=QW, qcap=qcap, under=under, RW=RW, ZW=ZW, PW=PW, qmax=qmax)


def c1_cfg_lines(role, fo, g, m, k, setting, n, nmax):
    return ["Unit C1: hyperbolic CORDIC, rotation mode, one datapath (x = y), range reduction by ln 2.",
            "Golden model: cordic_exp(n, c, fo=%d, guard=%d, iters=%d, const_frac=%d)" % (fo, g, m, k["P"]),
            "Role %s: %s" % (role.upper(), role_text(role, fo)),
            "Setting: %s; Fo = %d, guard g = %d, W = %d, iterations m = %d" % (setting, fo, g, k["W"], m),
            scope_line(role, n, nmax)]


def c1_const_lines(k):
    return ["Constants (cordic_constants): C = %d, P = %d, L = %d, Y0 = %d" % (k["C"], k["P"], k["L"], k["Y0"]),
            "  indices i = %s" % k["idx"],
            "  A_i       = %s" % k["A"]]


# ----------------------------------------------------------------------------------------------------------------
# unit generators; each returns (verilog text, manifest entry)
# ----------------------------------------------------------------------------------------------------------------

def gen_lut(role, fo, inreg=False):
    """inreg: the table with an input register in front of it (latency 2), the same register boundary as the
    unrolled units; the default is the table with an output register only (latency 1)."""
    c = role_c(role, fo)
    n, NB, nmax = input_set(role, fo)
    name = "lut_%s_fo%d" % (role, fo) + ("_ir" if inreg else "")
    table = M.lut_exp(n, c, fo)
    nz = int(np.count_nonzero(table))
    nzero = int(np.argmax(table == 0)) if (table == 0).any() else len(table)
    v = V()
    header(v, name, "B1 lookup table (logic ROM)" + (", with input register" if inreg else ""),
           ["Unit B1: y(n) = ref(n) = floor(2^Fo e^(-n c) + 1/2), a ROM indexed by n.",
            "Golden model: lut_exp(n, c, fo=%d)" % fo,
            "Role %s: %s" % (role.upper(), role_text(role, fo)),
            "Fo = %d; input n: %d bits; %d non-zero entries (n < %d), the rest is 0 (default branch)."
            % (fo, NB, nz, nzero), scope_line(role, n, nmax)],
           (["Interface (unrolled form): in_valid, n -> out_valid, y; input register and output register.",
             "Latency 2: inputs presented in cycle t give out_valid = 1 and y in cycle t + 2.",
             "y holds its value while out_valid = 0."] if inreg else
            ["Interface (single-cycle form): in_valid, n -> out_valid, y; registered output, no input register.",
             "Latency 1: inputs presented in cycle t give out_valid = 1 and y in cycle t + 1.",
             "y holds its value while out_valid = 0."]),
           ["Table: lut_exp over n = 0 .. %d." % int(n.max())])
    ports_pipe(v, name, NB, fo)
    if inreg:
        input_stage(v, NB)
    v("  reg [%d:0] %s;" % (fo, "y_c" if inreg else "rom_y"))
    v("  always @(*) begin")
    v("    case (%s)" % ("n_r" if inreg else "n"))
    for i, t in enumerate(table):
        if t != 0:
            v("      %s: %s = %s;" % (lit(NB, i), "y_c" if inreg else "rom_y", lit(fo + 1, t)))
    v("      default: %s = %s;" % ("y_c" if inreg else "rom_y", lit(fo + 1, 0)))
    v("    endcase")
    v("  end")
    v("")
    if inreg:
        output_reg(v, fo)
    else:
        v("  always @(posedge clk) begin")
        v("    if (!rst_n) out_valid <= 1'b0;")
        v("    else        out_valid <= in_valid;")
        v("  end")
        v("  always @(posedge clk) begin")
        v("    if (in_valid) y <= rom_y;")
        v("  end")
    v("endmodule")
    regs = dict(v_r=1, n_r=NB, out_valid=1, y=fo + 1) if inreg else dict(out_valid=1, y=fo + 1)
    ent = dict(name=name, unit="lut", method="B1", form="unrolled" if inreg else "single-cycle", protocol="pipe",
               role=role, c=c, fo=fo, params=dict(inreg=True) if inreg else dict(), setting="",
               setting_short="input register" if inreg else "-", NB=NB, latency=2 if inreg else 1, regs=regs,
               y=[int(t) for t in table], n_domain=nmax + 1,
               notes="%d non-zero ROM entries of %d bits" % (nz, fo + 1)
                     + ("; input register and output register" if inreg else ""))
    return v.text(), ent


def gen_cordic(role, fo, g, m, setting, form, short=None):
    c = role_c(role, fo)
    n, NB, nmax = input_set(role, fo)
    sh = c1_shadow(c, fo, g, m, n)
    k = sh["k"]
    W, idx, A = k["W"], k["idx"], k["A"]
    name = "cordic_%s_%s_fo%d_m%dg%d" % (form, role, fo, m, g)
    clamp = sh["yr_max"] > (1 << fo)
    YWs = [bl(hi) for (lo, hi) in sh["Y_rng"]]
    ZWs = [sbits(lo, hi) for (lo, hi) in sh["z_rng"]]
    v = V()
    if form == "iter":
        lat = m + 1
        YW = max(YWs)
        ZZW = max(ZWs + [sbits(-max(A), max(A))])
        SW = bl(max(idx))
        CNW = bl(m - 1)
        header(v, name, "C1 hyperbolic CORDIC, iterative form", c1_cfg_lines(role, fo, g, m, k, setting, n, nmax),
               ["Interface (iterative form): start, n -> busy, done, y.",
                "start is accepted only when busy = 0 (ignored while busy); n is sampled with start.",
                "Cycle 0 (start): Z, q, r are formed and loaded (z = -r, Y = Y0); cycles 1 .. %d: one rotation "
                "each;" % m,
                "Latency %d = %d iterations + 1: start in cycle t gives done = 1 (one cycle) and busy = 0 in cycle "
                "t + %d." % (lat, m, lat),
                "y is formed from the working registers (round shift by q + g); it is valid from done and held "
                "until the next start is accepted.",
                "Back to back: a new start may be given in the done cycle (one result every %d cycles)." % lat],
               c1_const_lines(k) + ["Widths: Y %d bits, z %d bits (two's complement), from the exhaustive "
                                    "ranges over n = 0 .. %d." % (YW, ZZW, int(n.max()))])
        ports_iter(v, name, NB, fo)
        fe = c1_front(v, "n", NB, fo, k, int(n.max()))
        v("  // working registers (no reset: they are loaded at start). fsm_encoding = \"none\" keeps Yosys from")
        v("  // re-encoding qr and cnt one-hot as state machines, so the netlist keeps the RTL's registers.")
        v("  reg  [%d:0] Yr;" % (YW - 1))
        v("  reg  [%d:0] zr;" % (ZZW - 1))
        if fe["qsig"]:
            v("  (* fsm_encoding = \"none\" *) reg [%d:0] qr;" % (fe["QW"] - 1))
        if fe["under"]:
            v("  reg         ur;")
        v("  (* fsm_encoding = \"none\" *) reg [%d:0] cnt;" % (CNW - 1))
        v("")
        v("  // iteration table: shift index i and angle constant A_i of iteration cnt (a selection chain, not a")
        v("  // case statement: Yosys turns a constant case behind a register into a ROM with a duplicated register)")
        v("  wire [%d:0] i_cur;" % (SW - 1))
        v("  wire [%d:0] a_cur;" % (ZZW - 1))
        select_chain(v, "cnt", CNW, "i_cur", SW, idx)
        select_chain(v, "cnt", CNW, "a_cur", ZZW, A)
        v("")
        v("  // one rotation: d = +1 if z >= 0; Y += d (Y >> i); z -= d A_i")
        v("  wire        d      = ~zr[%d];" % (ZZW - 1))
        v("  wire [%d:0] ysh    = Yr >> i_cur;" % (YW - 1))
        v("  wire [%d:0] y_next = Yr + (ysh ^ {%d{~d}}) + %s;" % (YW - 1, YW, zext("~d", 1, YW)))
        v("  wire [%d:0] z_next = zr + (a_cur ^ {%d{d}}) + %s;" % (ZZW - 1, ZZW, zext("d", 1, ZZW)))
        TZI = max(ZZW, fe["RW"] + 1)
        v("  wire [%d:0] z_ifull = %s - %s;   // -r" % (TZI - 1, lit(TZI, 0), zext("r_c", fe["RW"], TZI)))
        v("  wire [%d:0] z_init = z_ifull[%d:0];" % (ZZW - 1, ZZW - 1))
        v("")
        iter_control(v, CNW, m - 1)
        v("  always @(posedge clk) begin")
        v("    if (!busy) begin")
        v("      if (start) begin")
        v("        Yr  <= %s;" % lit(YW, k["Y0"]))
        v("        zr  <= z_init;")
        if fe["qsig"]:
            v("        qr  <= q_c;")
        if fe["under"]:
            v("        ur  <= under_c;")
        v("        cnt <= %s;" % lit(CNW, 0))
        v("      end")
        v("    end else begin")
        v("      Yr  <= y_next;")
        v("      zr  <= z_next;")
        v("      cnt <= cnt + %s;" % lit(CNW, 1))
        v("    end")
        v("  end")
        v("")
        round_out(v, "Yr", YW, "qr" if fe["qsig"] else None, fe["QW"], fe["qcap"], "ur" if fe["under"] else None,
                  g, fo, clamp)
        v("  assign y = y_c;")
        v("endmodule")
        regs = dict(busy=1, done=1, Yr=YW, zr=ZZW, cnt=CNW)
        if fe["qsig"]:
            regs["qr"] = fe["QW"]
        if fe["under"]:
            regs["ur"] = 1
        widths = dict(Y=YW, z=ZZW, cnt=CNW, Z=fe["ZW"], prod=fe["PW"], q_cap=fe["qcap"])
        protocol, form_txt = "iter", "iterative"
    else:
        lat = 2
        header(v, name, "C1 hyperbolic CORDIC, unrolled form", c1_cfg_lines(role, fo, g, m, k, setting, n, nmax),
               ["Interface (unrolled form): in_valid, n -> out_valid, y; one result per cycle.",
                "Registers at the input (n_r) and the output (y) only; the %d rotations are combinational." % m,
                "Latency 2: inputs presented in cycle t give out_valid = 1 and y in cycle t + 2.",
                "y holds its value while out_valid = 0."],
               c1_const_lines(k) + ["Per-stage widths (exhaustive ranges over n = 0 .. %d): Y %s, z %s"
                                    % (int(n.max()), YWs, ZWs[:m])])
        ports_pipe(v, name, NB, fo)
        input_stage(v, NB)
        fe = c1_front(v, "n_r", NB, fo, k, int(n.max()))
        v("  // rotations, stage j: d_j = (z_j >= 0); Y_(j+1) = Y_j + d_j (Y_j >> i_j); z_(j+1) = z_j - d_j A_j")
        v("  wire [%d:0] Ys0 = %s;" % (YWs[0] - 1, lit(YWs[0], k["Y0"])))
        TZ0 = max(fe["RW"] + 1, ZWs[0])
        v("  wire [%d:0] zf0 = %s - %s;" % (TZ0 - 1, lit(TZ0, 0), zext("r_c", fe["RW"], TZ0)))
        v("  wire [%d:0] zs0 = zf0[%d:0];" % (ZWs[0] - 1, ZWs[0] - 1))
        for j, (i, a) in enumerate(zip(idx, A)):
            yw0, yw1, zw0 = YWs[j], YWs[j + 1], ZWs[j]
            TW = max(yw0, yw1)
            v("  // stage %d: i = %d, A = %d" % (j, i, a))
            v("  wire         d%d   = ~zs%d[%d];" % (j, j, zw0 - 1))
            v("  wire [%d:0] ysh%d = %s;" % (TW - 1, j, zext(shr_fixed("Ys%d" % j, yw0, i), yw0, TW)))
            v("  wire [%d:0] yf%d  = %s + (ysh%d ^ {%d{~d%d}}) + %s;"
              % (TW - 1, j + 1, zext("Ys%d" % j, yw0, TW), j, TW, j, zext("~d%d" % j, 1, TW)))
            v("  wire [%d:0] Ys%d  = yf%d[%d:0];" % (yw1 - 1, j + 1, j + 1, yw1 - 1))
            if j < m - 1:                           # z after the last rotation is not needed
                zw1 = ZWs[j + 1]
                TZ = max(zw0, zw1, sbits(-a, a))
                v("  wire [%d:0] zf%d  = %s + (d%d ? %s : %s);"
                  % (TZ - 1, j + 1, sext("zs%d" % j, zw0, TZ), j, lit2c(TZ, -a), lit2c(TZ, a)))
                v("  wire [%d:0] zs%d  = zf%d[%d:0];" % (zw1 - 1, j + 1, j + 1, zw1 - 1))
        v("")
        round_out(v, "Ys%d" % m, YWs[m], fe["qsig"], fe["QW"], fe["qcap"], fe["under"], g, fo, clamp)
        output_reg(v, fo)
        v("endmodule")
        regs = dict(v_r=1, n_r=NB, out_valid=1, y=fo + 1)
        widths = dict(Y=YWs, z=ZWs[:m], Z=fe["ZW"], prod=fe["PW"], q_cap=fe["qcap"])
        protocol, form_txt = "pipe", "unrolled"
    ent = dict(name=name, unit="cordic_%s" % form, method="C1", form=form_txt, protocol=protocol, role=role, c=c,
               fo=fo, params=dict(guard=g, iters=m, const_frac=k["P"], W=W), setting=setting, NB=NB, latency=lat,
               regs=regs, y=[int(t) for t in sh["ym"]], n_domain=nmax + 1, widths=widths,
               setting_short=short or ("smallest (sizing.csv)" if setting.startswith("smallest")
                                       else "model default"),
               notes="clamp %s; q <= %d over the inputs; underflow comparator %s"
                     % ("needed" if clamp else "not needed", fe["qmax"], "yes" if fe["under"] else "no"))
    return v.text(), ent


def gen_bitprod(role, fo, g, form, csd_terms=None, tail_bits=0):
    c = role_c(role, fo)
    n, NB, nmax = input_set(role, fo)
    W = fo + g
    sh = b3_shadow(c, fo, g, n, NB, csd_terms, tail_bits)
    K = sh["K"]
    YW = bl(max(sh["Y_max"]))
    assert YW == W + 1
    clamp = sh["yr_max"] > (1 << fo)
    variant = csd_terms is not None or tail_bits > 0
    assert form == "unrolled" or not variant, "shift-and-add constants and the tail exist in the unrolled form only"
    name = "bitprod_%s_%s_fo%d_g%d" % (form, role, fo, g)
    if csd_terms is not None:
        name += "_csd%d" % csd_terms
    if tail_bits:
        name += "_tail%d" % tail_bits
    Kfull = M.bitprod_constants(c, fo, g, NB)
    if SET == "final":
        what = ("shift-and-add constants: every K_k replaced by spt_approx(K_k, %d), at most %d signed powers of "
                "two (after Heidarpur et al. 2019)" % (csd_terms, csd_terms) if csd_terms is not None else
                "full-precision constants") + (
            "; the lowest %d input bits have no constant, their value z is applied last as the factor (1 - z) "
            "(after Bahrami and Nazari 2024)" % tail_bits if tail_bits else "")
        cfg = ["Unit C3: product of constants selected by the bits of n, least significant bit first (the batch-1 "
               "unit B3 is its full-constant case).",
               "Variant: %s." % what,
               "Golden model: bitprod_exp(n, c, fo=%d, guard=%d, csd_terms=%s, tail_bits=%d, const_frac=%d) with "
               "b = %d input bits" % (fo, g, csd_terms, tail_bits, B3_CONST_FRAC, NB),
               "Role %s: %s" % (role.upper(), role_text(role, fo)),
               "Fo = %d, guard g = %d (smallest with max |err| <= 1 at this variant, model/sizing.py), W = %d"
               % (fo, g, W), scope_line(role, n, nmax)]
        consts = ["Constants (bitprod_constants): K_k = %s%s" % (
            K, " (k = %d .. %d are used)" % (tail_bits, NB - 1) if tail_bits else "")]
        if csd_terms is not None:
            consts.append("  full-precision K_k = %s" % Kfull)
        if tail_bits:
            consts.append("Tail: Ct = round(c 2^(W+P)) = %d (P = %d; the model's _rnd, bitprod_exp forms it inline)"
                          % (sh["Ct"], sh["P"]))
    else:
        cfg = ["Unit B3: product of constants selected by the bits of n, least significant bit first.",
               "Golden model: bitprod_exp(n, c, fo=%d, guard=%d) with b = %d input bits" % (fo, g, NB),
               "Role %s: %s" % (role.upper(), role_text(role, fo)),
               "Fo = %d, guard g = %d (smallest with max |err| <= 1), W = %d" % (fo, g, W),
               scope_line(role, n, nmax)]
        consts = ["Constants (bitprod_constants): K_k = %s" % K]
    v = V()
    if form == "iter":
        lat = NB + 1
        CNW = bl(NB - 1)
        KW = bl(max(K))
        assert KW >= W, "K_0 < 2^(W-1): the product slice below would be out of range"
        header(v, name, "%s bit-product exponential, iterative form" % ("C3" if SET == "final" else "B3"), cfg,
               ["Interface (iterative form): start, n -> busy, done, y.",
                "start is accepted only when busy = 0 (ignored while busy); n is sampled with start.",
                "Cycle 0 (start): Y = 2^W and n are loaded; cycles 1 .. %d: one input bit each "
                "(Y = (Y K_k) >> W if bit k is 1), one multiplier and a table of the K_k." % NB,
                "Latency %d = %d bits + 1: start in cycle t gives done = 1 (one cycle) and busy = 0 in cycle "
                "t + %d." % (lat, NB, lat),
                "y is formed from the working register (round shift by g); it is valid from done and held until "
                "the next start is accepted.",
                "Back to back: a new start may be given in the done cycle (one result every %d cycles)." % lat],
               consts)
        ports_iter(v, name, NB, fo)
        PW = YW + KW
        v("  // working registers (no reset: they are loaded at start). fsm_encoding = \"none\" keeps Yosys from")
        v("  // re-encoding cnt one-hot as a state machine, so the netlist keeps the RTL's registers.")
        v("  reg  [%d:0] Yr;" % (YW - 1))
        v("  reg  [%d:0] nr;" % (NB - 1))
        v("  (* fsm_encoding = \"none\" *) reg [%d:0] cnt;" % (CNW - 1))
        v("")
        v("  // constant table K_cnt (a selection chain, not a case statement: Yosys turns a constant case behind a")
        v("  // register into a ROM with a duplicated register)")
        v("  wire [%d:0] k_cur;" % (KW - 1))
        select_chain(v, "cnt", CNW, "k_cur", KW, K)
        v("  wire [%d:0] prod  = %s * %s;" % (PW - 1, zext("Yr", YW, PW), zext("k_cur", KW, PW)))
        v("  wire [%d:0] y_mul = prod[%d:%d];   // (Y K) >> W" % (YW - 1, W + YW - 1, W))
        v("")
        iter_control(v, CNW, NB - 1)
        v("  always @(posedge clk) begin")
        v("    if (!busy) begin")
        v("      if (start) begin")
        v("        Yr  <= %s;" % lit(YW, 1 << W))
        v("        nr  <= n;")
        v("        cnt <= %s;" % lit(CNW, 0))
        v("      end")
        v("    end else begin")
        v("      if (nr[0]) Yr <= y_mul;")
        v("      nr  <= %s;" % ("{1'b0, nr[%d:1]}" % (NB - 1) if NB > 1 else "1'b0"))
        v("      cnt <= cnt + %s;" % lit(CNW, 1))
        v("    end")
        v("  end")
        v("")
        round_out(v, "Yr", YW, None, 0, 0, None, g, fo, clamp)
        v("  assign y = y_c;")
        v("endmodule")
        regs = dict(busy=1, done=1, Yr=YW, nr=NB, cnt=CNW)
        protocol, form_txt = "iter", "iterative"
        widths = dict(Y=YW, K=KW, prod=PW, cnt=CNW)
    else:
        lat = 2
        stages = ("%d constant-multiplier stages in between." % NB if not variant else
                  "%d constant stages%s%s in between."
                  % (NB - tail_bits, " (shift-and-add)" if csd_terms is not None and CSD_FORM == "terms" else "",
                     ", then the tail multiplier and subtractor" if tail_bits else ""))
        header(v, name, "%s bit-product exponential, unrolled form" % ("C3" if SET == "final" else "B3"), cfg,
               ["Interface (unrolled form): in_valid, n -> out_valid, y; one result per cycle.",
                "Registers at the input (n_r) and the output (y) only; " + stages,
                "Latency 2: inputs presented in cycle t give out_valid = 1 and y in cycle t + 2.",
                "y holds its value while out_valid = 0."],
               consts)
        ports_pipe(v, name, NB, fo)
        input_stage(v, NB)
        PW = YW + W                      # Y <= 2^W and K_k <= 2^W: the product fits 2W + 1 bits
        v("  // stage k: Y_(k+1) = bit k of n ? (Y_k K_k) >> W : Y_k")
        if csd_terms is not None and CSD_FORM == "terms":
            v("  // Y_k K_k is written as the shifted additions of spt_approx (exact sum, then one floor shift by W)")
        v("  wire [%d:0] Yb%d = %s;" % (YW - 1, tail_bits, lit(YW, 1 << W)))
        n_terms = []
        for kk, Kk in enumerate(K):
            if kk < tail_bits:
                continue
            assert 0 <= Kk <= (1 << W)
            if Kk == (1 << W):
                v("  wire [%d:0] Yb%d = Yb%d;   // K_%d = 2^W: no change" % (YW - 1, kk + 1, kk, kk))
            elif Kk == 0:
                v("  wire [%d:0] Yb%d = n_r[%d] ? %s : Yb%d;   // K_%d = 0"
                  % (YW - 1, kk + 1, kk, lit(YW, 0), kk, kk))
            elif csd_terms is not None and CSD_FORM == "terms":
                terms = b3_terms(Kfull[kk], csd_terms)
                assert terms[0][0] > 0
                n_terms.append(len(terms))
                expr = shl_fixed("Yb%d" % kk, YW, terms[0][1], PW)
                for sg, e in terms[1:]:
                    expr += " %s %s" % ("+" if sg > 0 else "-", shl_fixed("Yb%d" % kk, YW, e, PW))
                v("  // K_%d = %d = %s (full-precision constant %d)"
                  % (kk, Kk, " ".join("%s2^%d" % ("+" if sg > 0 else "-", e) for sg, e in terms), Kfull[kk]))
                v("  wire [%d:0] p%d  = %s;" % (PW - 1, kk, expr))
                v("  wire [%d:0] Yb%d = n_r[%d] ? p%d[%d:%d] : Yb%d;" % (YW - 1, kk + 1, kk, kk, PW - 1, W, kk))
            else:
                v("  wire [%d:0] p%d  = %s * %s;" % (PW - 1, kk, zext("Yb%d" % kk, YW, PW), lit(PW, Kk)))
                v("  wire [%d:0] Yb%d = n_r[%d] ? p%d[%d:%d] : Yb%d;" % (YW - 1, kk + 1, kk, kk, PW - 1, W, kk))
        v("")
        last = "Yb%d" % NB
        widths = dict(Y=YW, prod=PW)
        if tail_bits:
            Ct, P = sh["Ct"], sh["P"]
            u = Ct.bit_length() - 1
            assert Ct == (1 << u) and u >= P, "tail: only c = a power of two is implemented (Ct = %d)" % Ct
            sft = u - P                                  # T = (n mod 2^tail_bits) << sft, the rounding adds nothing
            TW = tail_bits + sft
            TPW = YW + TW
            SW = TPW - W
            assert sh["T_max"] < (1 << TW) and 1 <= SW <= YW and sh["sub_max"] < (1 << SW)
            v("  // tail: T = ((n mod 2^%d) Ct + 2^(P-1)) >> P = (n mod 2^%d) << %d, because Ct = 2^%d;"
              % (tail_bits, tail_bits, sft, u))
            v("  //       Y <- Y - ((Y T) >> W), the first-order factor (1 - z)")
            v("  wire [%d:0] t_c    = %s;" % (TW - 1, "{n_r[%d:0], %d'd0}" % (tail_bits - 1, sft) if sft
                                              else "n_r[%d:0]" % (tail_bits - 1)))
            v("  wire [%d:0] t_prod = %s * %s;" % (TPW - 1, zext(last, YW, TPW), zext("t_c", TW, TPW)))
            v("  wire [%d:0] Yt     = %s - %s;" % (YW - 1, last, zext("t_prod[%d:%d]" % (TPW - 1, W), SW, YW)))
            v("")
            last = "Yt"
            widths.update(T=TW, tail_prod=TPW)
        round_out(v, last, YW, None, 0, 0, None, g, fo, clamp)
        output_reg(v, fo)
        v("endmodule")
        regs = dict(v_r=1, n_r=NB, out_valid=1, y=fo + 1)
        protocol, form_txt = "pipe", "unrolled"
    if SET == "final":
        st = "smallest guard (min_bitprod%s)" % ("_terms" if csd_terms is not None else "")
        notes = "%d constants; clamp %s" % (NB - tail_bits, "needed" if clamp else "not needed")
        if csd_terms is not None:
            notes += "; constants = spt_approx(K, %d)%s" % (csd_terms, (
                ", written as shifted additions (%d .. %d terms per stage that is not a wire)"
                % (min(n_terms), max(n_terms)) if n_terms else "") if CSD_FORM == "terms" else ", written as Y * K")
        if tail_bits:
            notes += "; tail of %d input bits: one %d x %d multiplier and a subtractor" % (tail_bits, YW, tail_bits)
        return v.text(), dict(
            name=name, unit="bitprod_%s" % form, method="C3", form=form_txt, protocol=protocol, role=role, c=c,
            fo=fo, params=dict(guard=g, csd_terms=csd_terms, tail_bits=tail_bits, const_frac=B3_CONST_FRAC, W=W, b=NB),
            setting=st, setting_short=st, NB=NB, latency=lat, regs=regs, y=[int(t) for t in sh["ym"]],
            n_domain=nmax + 1, widths=widths, notes=notes)
    ent = dict(name=name, unit="bitprod_%s" % form, method="B3", form=form_txt, protocol=protocol, role=role, c=c,
               fo=fo, params=dict(guard=g, W=W, b=NB), setting="smallest guard", setting_short="smallest guard", NB=NB,
               latency=lat, regs=regs,
               y=[int(t) for t in sh["ym"]], n_domain=nmax + 1, widths=widths,
               notes="%d constants; clamp %s" % (NB, "needed" if clamp else "not needed"))
    return v.text(), ent


def thr_chain(v, out, OW, items, ge):
    """out = the value of the first item whose threshold |z| reaches (items = [(index, value), ...] in rising index
    order, i.e. falling threshold; ge[index] is the comparison signal). The last value also covers smaller |z|."""
    v("  assign %s =" % out)
    for j, val in items[:-1]:
        v("    %s ? %s :" % (ge[j], lit(OW, val)))
    v("    %s;" % lit(OW, items[-1][1]))


def gen_recode(role, fo, g, s, max_iters=None):
    """C2 angle-recoding CORDIC, one step per cycle; the latency is the model's step count + 1."""
    c = role_c(role, fo)
    n, NB, nmax = input_set(role, fo)
    sh = c2_shadow(c, fo, g, s, n, max_iters)
    k = sh["k"]
    W, P, T, lim, binds = k["W"], k["P"], sh["T"], sh["lim"], sh["binds"]
    A, Ep, Em, thr = sh["A"], sh["Ep"], sh["Em"], sh["thr"]
    um, up = sh["used_m"], sh["used_p"]
    used = sorted(set(um) | set(up))
    assert used and um and lim >= 1, "no step is ever made"
    name = "recode_iter_%s_fo%d_g%ds%d" % (role, fo, g, s) + ("" if max_iters is None else "m%d" % max_iters)
    clamp = sh["yr_max"] > (1 << fo)
    YW = W + 1
    bypass = sh["y_step_max"] < (1 << W)         # after its first step Y < 2^W: bit W of Yr marks "Y = 2^W"
    AW = bl(sh["a_max"])
    AAW = bl(max(int(A[j]) for j in used))
    DW = max(AW, AAW)
    EMW = bl(max(int(Em[j]) for j in um))
    EPW = bl(max(int(Ep[j]) for j in up)) if up else 0
    EW = max(EMW, EPW)
    MW = W if bypass else YW                     # multiplicand width
    PW = MW + EW
    assert EMW <= W <= EW and T < (1 << AW) and T == 1 << (T.bit_length() - 1)
    tb_ = T.bit_length() - 1                     # T = 2^tb_
    CNW = bl(lim - 1)
    steps = sh["im"]                             # the model's step count (0 where the input underflows)
    n_under = sh["n_under"]
    dom = steps[: nmax + 1]
    st = dict(min=int(dom.min()), avg=float(dom.mean()), max=int(dom.max()))
    under_t = ("none of the input codes underflows" if n_under is None else
               "n >= %d underflows (q > Fo + 1, y = 0): no step is made there" % n_under)
    v = V()
    header(v, name, "C2 angle-recoding hyperbolic CORDIC, iterative form (data-dependent latency)",
           ["Unit C2: angle-recoding hyperbolic CORDIC (after Wu et al. 2021 and Wang et al. 2026), one datapath, "
            "one step of the spec per clock cycle.",
            "Golden model: recode_exp(n, c, fo=%d, guard=%d, stop_bits=%d, max_iters=%s, const_frac=%d)"
            % (fo, g, s, max_iters, P),
            "Role %s: %s" % (role.upper(), role_text(role, fo)),
            "Setting: smallest (guard, stop_bits) with max error <= 1 LSB (model/sizing.py min_recode); Fo = %d, "
            "guard g = %d, W = %d," % (fo, g, W),
            "  stop threshold T = 2^(W - stop_bits) = %d, step limit %d (%s)."
            % (T, lim, "it ends some inputs: step counter" if binds else
               "never reached over the inputs: no step counter"),
            scope_line(role, n, nmax),
            "Steps = the model's step count (return_iters); %s." % under_t,
            "  %d .. %d steps, average %.3f over the role's domain n = 0 .. %d; at most %d over all input codes."
            % (st["min"], st["max"], st["avg"], nmax, int(steps.max()))],
           ["Interface (iterative form): start, n -> busy, done, y.",
            "start is accepted only when busy = 0 (ignored while busy); n is sampled with start.",
            "Cycle 0 (start): Z, q, r are formed and loaded (|z| = r, sign minus, Y = 2^W). Every following busy "
            "cycle makes one step:",
            "  index i from |z|, A_i and E_i from the ROM, Y <- (Y E_i) >> W, z <- z -/+ A_i.",
            "LATENCY = STEPS + 1 (fixed overhead 1, the load cycle): start in cycle t gives done = 1 (one cycle) and "
            "busy = 0 in cycle t + steps + 1,",
            "  where steps is the model's step count of this input (%d .. %d cycles here; an input with r < T, or "
            "one that underflows, makes no step and is done in cycle t + 1)."
            % (int(steps.min()) + 1, int(steps.max()) + 1),
            "y is formed from the working registers (round shift by q + g); it is valid from done and held "
            "until the next start is accepted.",
            "Back to back: a new start may be given in the done cycle."],
           ["Constants: C = %d, P = %d (as in recode_exp), L = %d (recode_constants)" % (k["C"], P, k["L"]),
            "Residual in sign-magnitude form: ar = |z|, sr = 1 when z < 0. z = -r at load, so nothing is negated "
            "there; a step is |z| <- | |z| - A_i |, and the sign flips on a borrow.",
            "Index: i = the first j with |z| >= thr_j; thr_j = 3 2^(W-j-2) (2 and 1 for the last two) is the "
            "model's rule (leading one and the bit below it) as bit tests.",
            "  indices that occur over all inputs: %s with z < 0, %s with z >= 0; thr_j = %s"
            % (um, up, [thr[j] for j in used]),
            "ROM (only the entries that occur): A_i = %s" % [int(A[j]) for j in used],
            "  E-_i = %s (z < 0)" % [int(Em[j]) for j in um],
            "  E+_i = %s (z >= 0)" % [int(Ep[j]) for j in up],
            ("Multiplier: %d x %d bits, Y[%d:0] times E. Y = 2^W only before the first step, where (2^W E) >> W = E: "
             "bit W of Yr selects E- directly, and the multiplier has no row for it." % (MW, EW, W - 1)) if bypass
            else "Multiplier: %d x %d bits, Y times E." % (MW, EW),
            "Stop test |z| < T: on the residual that is being written (a_next), and on r at load, so the last step "
            "and the stop share a cycle; done and busy are registers.",
            "Widths (exhaustive ranges over n = 0 .. %d): Y %d bits, |z| %d bits, A %d bits, E %d bits."
            % (int(n.max()), YW, AW, AAW, EW)])
    ports_iter(v, name, NB, fo)
    fe = c1_front(v, "n", NB, fo, k, int(n.max()))
    RW = fe["RW"]
    assert AW <= RW
    v("  // working registers (no reset: they are loaded at start). fsm_encoding = \"none\" keeps Yosys from")
    v("  // re-encoding qr and cnt as state machines, so the netlist keeps the RTL's registers.")
    v("  reg  [%d:0] Yr;" % (YW - 1))
    v("  reg  [%d:0] ar;   // |z|" % (AW - 1))
    if up:
        v("  reg         sr;   // 1: z < 0")
    if fe["qsig"]:
        v("  (* fsm_encoding = \"none\" *) reg [%d:0] qr;" % (fe["QW"] - 1))
    if fe["under"]:
        v("  reg         ur;")
    if binds:
        v("  (* fsm_encoding = \"none\" *) reg [%d:0] cnt;" % (CNW - 1))
    v("")
    # |z| >= 2^m is hi_m = |ar[AW-1:m]; |z| >= 3 2^(m-1) is hi_(m+1) | (ar[m] & ar[m-1])
    # (the last entry of a selection chain needs no comparison)
    cond = sorted(set(used[:-1]) | set(um[:-1]) | set(up[:-1]))
    need, form_ = {}, {}
    for j in cond:
        t = thr[j]
        kk = t.bit_length() - 1
        assert t == (1 << kk) or t == 3 << (kk - 1), t
        form_[j] = (kk, t == (1 << kk))
        need[j] = kk if t == (1 << kk) else kk + 1
    lo = min(need.values()) if need else AW
    v("  // index selection: hi_m = |ar[%d:m] (|z| >= 2^m); ge_j = (|z| >= thr_j)" % (AW - 1))
    for m in range(AW - 1, lo - 1, -1):
        v("  wire        hi_%d = %s;" % (m, "ar[%d]" % m if m == AW - 1 else "ar[%d] | hi_%d" % (m, m + 1)))
    ge = {}
    for j in cond:
        kk, pow2 = form_[j]
        if pow2:
            expr = "hi_%d" % kk
        else:
            expr = ("hi_%d | " % (kk + 1) if kk + 1 < AW else "") + "(ar[%d] & ar[%d])" % (kk, kk - 1)
        ge[j] = "ge_%d" % j
        v("  wire        ge_%d = %s;   // |z| >= %d: index <= %d" % (j, expr, thr[j], j))
    v("  // ROM: angle A_i and step factor E_i of the selected index (selection chains, no case statement)")
    v("  wire [%d:0] a_cur;" % (AAW - 1))
    thr_chain(v, "a_cur", AAW, [(j, A[j]) for j in used], ge)
    v("  wire [%d:0] em_cur;   // E-_i = round(e^(-atanh 2^-i) 2^W)" % (EMW - 1))
    thr_chain(v, "em_cur", EMW, [(j, Em[j]) for j in um], ge)
    if up:
        v("  wire [%d:0] ep_cur;   // E+_i = round(e^(+atanh 2^-i) 2^W)" % (EPW - 1))
        thr_chain(v, "ep_cur", EPW, [(j, Ep[j]) for j in up], ge)
        v("  wire [%d:0] e_cur = sr ? %s : %s;" % (EW - 1, zext("em_cur", EMW, EW), zext("ep_cur", EPW, EW)))
    else:
        v("  wire [%d:0] e_cur = em_cur;" % (EW - 1))
    v("")
    v("  // one step: Y <- (Y E) >> W; |z| <- | |z| - A_i |")
    if bypass:
        v("  wire [%d:0] prod   = %s * %s;" % (PW - 1, zext("Yr[%d:0]" % (W - 1), W, PW), zext("e_cur", EW, PW)))
        v("  wire [%d:0] y_mul  = Yr[%d] ? %s : %s;   // Yr[%d]: Y = 2^W, first step, (2^W E-) >> W = E-"
          % (YW - 1, W, zext("em_cur", EMW, YW), zext("prod[%d:%d]" % (2 * W - 1, W), W, YW), W))
    else:
        v("  wire [%d:0] prod   = %s * %s;" % (PW - 1, zext("Yr", YW, PW), zext("e_cur", EW, PW)))
        v("  wire [%d:0] y_mul  = prod[%d:%d];   // (Y E) >> W" % (YW - 1, W + YW - 1, W))
    v("  wire [%d:0] d_full = %s - %s;   // bit %d: borrow, |z| < A_i"
      % (DW, zext("ar", AW, DW + 1), zext("a_cur", AAW, DW + 1), DW))
    v("  wire [%d:0] d_neg  = ~d_full[%d:0] + %s;" % (DW - 1, DW - 1, lit(DW, 1)))
    v("  wire [%d:0] d_abs  = d_full[%d] ? d_neg : d_full[%d:0];" % (DW - 1, DW, DW - 1))
    v("  wire [%d:0] a_next = %s;" % (AW - 1, "d_abs" if DW == AW else "d_abs[%d:0]" % (AW - 1)))
    if up:
        v("  wire        s_next = sr ^ d_full[%d];" % DW)
    v("  // stop test |z| < T = %d on the next residual, and on r at load%s%s"
      % (T, " (no step either on underflow: y = 0)" if fe["under"] else "", "; step limit %d" % lim if binds else ""))
    stop_n = "~(|a_next[%d:%d])" % (AW - 1, tb_)
    if binds:
        stop_n = "%s | (cnt == %s)" % (stop_n, lit(CNW, lim - 1))
    v("  wire        stop_n = %s;" % stop_n)
    v("  wire        stop_0 = %s~(|r_c[%d:%d]);" % ("under_c | " if fe["under"] else "", RW - 1, tb_))
    v("")
    v("  // control: start is accepted when busy = 0; busy covers the steps; done pulses for one cycle")
    v("  always @(posedge clk) begin")
    v("    if (!rst_n) begin")
    v("      busy <= 1'b0;")
    v("      done <= 1'b0;")
    v("    end else if (!busy) begin")
    v("      busy <= start & ~stop_0;")
    v("      done <= start & stop_0;")
    v("    end else begin")
    v("      busy <= ~stop_n;")
    v("      done <= stop_n;")
    v("    end")
    v("  end")
    v("")
    v("  always @(posedge clk) begin")
    v("    if (!busy) begin")
    v("      if (start) begin")
    v("        Yr  <= %s;" % lit(YW, 1 << W))
    v("        ar  <= %s;" % ("r_c" if RW == AW else "r_c[%d:0]" % (AW - 1)))
    if up:
        v("        sr  <= 1'b1;")
    if fe["qsig"]:
        v("        qr  <= q_c;")
    if fe["under"]:
        v("        ur  <= under_c;")
    if binds:
        v("        cnt <= %s;" % lit(CNW, 0))
    v("      end")
    v("    end else begin")
    v("      Yr  <= y_mul;")
    v("      ar  <= a_next;")
    if up:
        v("      sr  <= s_next;")
    if binds:
        v("      cnt <= cnt + %s;" % lit(CNW, 1))
    v("    end")
    v("  end")
    v("")
    round_out(v, "Yr", YW, "qr" if fe["qsig"] else None, fe["QW"], fe["qcap"], "ur" if fe["under"] else None,
              g, fo, clamp)
    v("  assign y = y_c;")
    v("endmodule")
    regs = dict(busy=1, done=1, Yr=YW, ar=AW)
    if up:
        regs["sr"] = 1
    if fe["qsig"]:
        regs["qr"] = fe["QW"]
    if fe["under"]:
        regs["ur"] = 1
    if binds:
        regs["cnt"] = CNW
    setting = "smallest (guard, stop_bits) (min_recode)"
    ent = dict(name=name, unit="recode_iter", method="C2", form="iterative", protocol="iter", tb="tb_iterv",
               role=role, c=c, fo=fo,
               params=dict(guard=g, stop_bits=s, max_iters=max_iters, const_frac=P, W=W), setting=setting,
               setting_short=setting, NB=NB,
               latency=int(steps.max()) + 1, variable_latency=True, latency_overhead=1,
               latency_min=st["min"] + 1, latency_max=st["max"] + 1, latency_avg=round(st["avg"] + 1, 4),
               steps_min=st["min"], steps_max=st["max"], steps_avg=round(st["avg"], 4),
               latency_rule="latency = 1 + steps; steps = the model's step count of the input (recode_exp with "
                            "return_iters=True). steps_* and latency_min/max/avg: over the role's domain, every "
                            "code equally likely; *_all: over all input codes; latency = the largest over all "
                            "input codes",
               steps_min_all=int(steps.min()), steps_max_all=int(steps.max()), steps_sum_all=int(steps.sum()),
               steps_avg_all=round(float(steps.mean()), 4),
               regs=regs, y=[int(t) for t in sh["ym"]], steps=[int(t) for t in steps], n_domain=nmax + 1,
               widths=dict(Y=YW, z_mag=AW, A=AAW, E=EW, mul=[MW, EW], Z=fe["ZW"], prod=fe["PW"], q_cap=fe["qcap"]),
               rom=dict(index_neg=um, index_pos=up, thr=[thr[j] for j in used]),
               notes="multiplier %d x %d%s; ROM %d + %d entries; step limit %s; clamp %s; q <= %d; underflow "
                     "comparator %s"
                     % (MW, EW, " (first step bypassed)" if bypass else "", len(um), len(up),
                        "counter" if binds else "never reached, no counter", "needed" if clamp else "not needed",
                        fe["qmax"], "yes" if fe["under"] else "no"))
    return v.text(), ent


def gen_tracemul(fo):
    """The multiplier that applies an exponential code to a stored trace: y = (X e + 2^(Fo-1)) >> Fo, n = {X, e}."""
    XB, EB = fo + TM.INT_BITS, fo + 1
    NB, YB = XB + EB, XB
    emax = 1 << fo
    name = "tracemul_mul_fo%d" % fo
    if NB <= 14:                                  # every pair (X, e <= 2^Fo)
        X, e = np.meshgrid(np.arange(1 << XB, dtype=np.int64), np.arange(emax + 1, dtype=np.int64), indexing="ij")
        X, e = X.ravel(), e.ravel()
        vec_text = "every pair X = 0 .. %d, e = 0 .. %d" % ((1 << XB) - 1, emax)
    else:                                         # corners plus a dense random sample
        xall, eall = np.arange(1 << XB, dtype=np.int64), np.arange(emax + 1, dtype=np.int64)
        xc = np.array(sorted({0, 1, 2, 3, emax // 2 - 1, emax // 2, emax - 1, emax, emax + 1, (1 << (XB - 1)) - 1,
                              1 << (XB - 1), (1 << XB) - 2, (1 << XB) - 1}), dtype=np.int64)
        ec = np.array(sorted({0, 1, emax // 2, emax - 1, emax}), dtype=np.int64)
        rng = np.random.default_rng(20261204 + fo)
        nrand = 1 << 15
        parts = [np.stack(np.meshgrid(xc, eall, indexing="ij"), -1).reshape(-1, 2),
                 np.stack(np.meshgrid(xall, ec, indexing="ij"), -1).reshape(-1, 2)]
        rand = np.stack([rng.integers(0, 1 << XB, nrand), rng.integers(0, emax + 1, nrand)], -1)
        while True:                               # the testbench's permutation needs gcd(37, NV) = 1
            pairs = np.unique(np.concatenate(parts + [rand[:nrand]]), axis=0)
            if math.gcd(37, len(pairs)) == 1:
                break
            nrand -= 1                            # drop random pairs only, never a corner
        X, e = pairs[:, 0], pairs[:, 1]
        vec_text = ("%d pairs: %d corner values of X with every e, every X with e in %s, and %d random pairs "
                    "(numpy default_rng(%d))" % (len(pairs), len(xc), ec.tolist(), nrand, 20261204 + fo))
    nn = (X << EB) | e
    y = TM.trace_mul(nn, None, fo)
    prod = X * e + (1 << (fo - 1))
    assert np.array_equal(y, prod >> fo) and int(y.max()) < (1 << YB)   # the limit never acts for e <= 2^Fo
    PW = XB + EB
    assert int(prod.max()) < (1 << PW)
    v = V()
    header(v, name, "trace multiplier (applies an exponential code to a stored trace)",
           ["Unit tracemul: y = (X e + 2^(Fo-1)) >> Fo, the trace update X <- round(X e) of an event-driven "
            "learning engine.",
            "Golden model: trace_mul(n, c, fo=%d) of model/trace_mul.py (c is not used)." % fo,
            "Role MUL. Input n = {X, e}: X = n[%d:%d], the trace, %d fraction bits and %d integer bits; "
            "e = n[%d:0], an exponential output code, 0 .. 2^Fo = %d." % (NB - 1, EB, fo, TM.INT_BITS, fo, emax),
            "Output y: the format of X (%d bits)." % YB,
            "Bit-exact with the model for every X and every e = 0 .. %d. For these, y <= X, so the model's limit "
            "2^(Fo+5) - 1 never acts and the unit has no limiter;" % emax,
            "  e = %d .. %d are not exponential codes and give unspecified outputs." % (emax + 1, (1 << EB) - 1)],
           ["Interface (unrolled form): in_valid, n -> out_valid, y; one result per cycle.",
            "Registers at the input (n_r) and the output (y) only; one %d x %d multiplier and the rounding adder "
            "in between." % (XB, EB),
            "Latency 2: inputs presented in cycle t give out_valid = 1 and y in cycle t + 2.",
            "y holds its value while out_valid = 0."],
           [])
    ports_pipe(v, name, NB, fo, yb=YB)
    input_stage(v, NB)
    v("  wire [%d:0] x_r  = n_r[%d:%d];" % (XB - 1, NB - 1, EB))
    v("  wire [%d:0] e_r  = n_r[%d:0];" % (EB - 1, EB - 1))
    v("  wire [%d:0] prod = %s * %s;" % (PW - 1, zext("x_r", XB, PW), zext("e_r", EB, PW)))
    v("  wire [%d:0] psum = prod + %s;   // round: add half an output LSB" % (PW - 1, lit(PW, 1 << (fo - 1))))
    v("  wire [%d:0] y_c  = psum[%d:%d];" % (YB - 1, fo + YB - 1, fo))
    v("")
    output_reg(v, fo)
    v("endmodule")
    ent = dict(name=name, unit="tracemul", method="MUL", form="unrolled", protocol="pipe", role="mul", c=None,
               fo=fo, params=dict(int_bits=TM.INT_BITS), setting="", setting_short="-", NB=NB, YB=YB, latency=2,
               regs=dict(v_r=1, n_r=NB, out_valid=1, y=YB), n=[int(t) for t in nn], y=[int(t) for t in y],
               n_domain=(1 << XB) * (emax + 1), widths=dict(X=XB, e=EB, prod=PW),
               notes="exactness domain: every X, e = 0 .. %d (no limiter); vectors: %s" % (emax, vec_text))
    return v.text(), ent


def gen_pow2(role, fo, g=None, F=None):
    c = role_c(role, fo)
    n, NB, nmax = input_set(role, fo)
    g = B4_GUARD if g is None else g             # batch 1: the model's default guard
    F = fo + 1 if F is None else F               # batch 1: frac_bits = Fo + 1
    W = fo + g
    sh = b4_shadow(c, fo, g, F, n)
    Cu, P, T = sh["Cu"], sh["P"], sh["T"]
    clamp = sh["yr_max"] > (1 << fo)
    name = "pow2_%s_fo%d_f%dg%d" % (role, fo, F, g)
    nfmax = int(n.max())
    half = 1 << (P - 1)
    PW = bl(nfmax * Cu + half)
    Umax = (nfmax * Cu + half) >> P
    UW = bl(Umax)
    qmax = Umax >> F
    qcap = min(qmax, fo + 1)
    has_under = qmax >= fo + 2
    TW = bl(int(T.max()))
    v = V()
    header(v, name, "B4 2^x exponential (shift plus fraction table), single-pass form",
           ["Unit B4: e^(-x) = 2^(-x log2 e): U = n Cu (F fraction bits), shift by q = U >> F, table T[U mod 2^F].",
            "Golden model: pow2_exp(n, c, fo=%d, guard=%d, frac_bits=%d, mode='table', const_frac=%d)"
            % (fo, g, F, P),
            "Role %s: %s" % (role.upper(), role_text(role, fo)),
            "Fo = %d, guard g = %d%s, frac_bits F = %d%s, W = %d; table of %d x %d bits"
            % (fo, g, " (the model's default)" if g == B4_GUARD else "", F, " (= Fo + 1)" if F == fo + 1 else "",
               W, 1 << F, TW), scope_line(role, n, nmax)],
           ["Interface (unrolled form): in_valid, n -> out_valid, y; one result per cycle.",
            "Registers at the input (n_r) and the output (y) only; multiplier, table and shifter in between.",
            "Latency 2: inputs presented in cycle t give out_valid = 1 and y in cycle t + 2.",
            "y holds its value while out_valid = 0."],
           ["Constants: Cu = round(c log2(e) 2^(F+P)) = %d (P = %d, the model's _rnd; pow2_exp has no constants "
            "function), T = pow2_table(fo, g, F, 'table')." % (Cu, P),
            "q <= %d over n = 0 .. %d%s." % (qmax, nfmax, "" if has_under else " (no underflow possible)")])
    ports_pipe(v, name, NB, fo)
    input_stage(v, NB)
    v("  // exponent: U = (n*Cu + 2^(P-1)) >> P; q = U >> F; f = U mod 2^F")
    v("  wire [%d:0] u_prod = %s * %s;" % (PW - 1, zext("n_r", NB, PW), lit(PW, Cu)))
    v("  wire [%d:0] u_sum  = u_prod + %s;" % (PW - 1, lit(PW, half)))
    v("  wire [%d:0] U      = u_sum[%d:%d];" % (UW - 1, PW - 1, P))
    fW = min(F, UW)
    v("  wire [%d:0] f      = %s;" % (F - 1, zext("U[%d:0]" % (fW - 1), fW, F)))
    QW = 0
    under = None
    if qmax > 0:
        QW = UW - F
        v("  wire [%d:0] q      = U[%d:%d];" % (QW - 1, UW - 1, F))
        if has_under:
            v("  wire        under  = (q >= %s);   // q + g > W + 1: output 0" % lit(QW, fo + 2))
            under = "under"
    v("")
    v("  // fraction table T[f] = round(2^(-f/2^F) 2^W)")
    v("  reg  [%d:0] T;" % (TW - 1))
    v("  always @(*) begin")
    v("    case (f)")
    for j, t in enumerate(T):
        v("      %s: T = %s;" % (lit(F, j), lit(TW, t)))
    v("      default: T = %s;" % lit(TW, 0))
    v("    endcase")
    v("  end")
    v("")
    round_out(v, "T", TW, "q" if qmax > 0 else None, QW, qcap, under, g, fo, clamp)
    output_reg(v, fo)
    v("endmodule")
    ent = dict(name=name, unit="pow2", method="B4", form="unrolled", protocol="pipe", role=role, c=c, fo=fo,
               params=dict(guard=g, frac_bits=F, const_frac=P, W=W),
               setting=("frac_bits = Fo + 1" if F == fo + 1 else "frac_bits = %d" % F) + ", guard = %d" % g,
               setting_short=("F = Fo + 1" if F == fo + 1 else "F = %d" % F) + ", g = %d" % g,
               NB=NB, latency=2, regs=dict(v_r=1, n_r=NB, out_valid=1, y=fo + 1), y=[int(t) for t in sh["ym"]],
               n_domain=nmax + 1,
               widths=dict(U=UW, prod=PW, T=TW, q=QW),
               notes="table %d x %d bit; q <= %d; clamp %s" % (1 << F, TW, qmax, "needed" if clamp else "not needed"))
    return v.text(), ent


def gen_shiftdecay(fo, k=None, g=None, rounding=None):
    k = B2_K if k is None else k
    g = k - 1 if g is None else g                # batch 1: guard = k - 1, rounding "round"
    W = fo + g
    rnd = B2_ROUNDING if rounding is None else rounding
    add_c, add_t = {"round": (1 << (k - 1), "2^(k-1)"), "ceil": ((1 << k) - 1, "2^k - 1")}[rnd]
    g_t = "guard g = k - 1 = %d" % g if g == k - 1 else "guard g = %d" % g
    ce = M.shift_decay_c_eff(k)
    steps_dom = math.ceil((fo + 2) * math.log(2) / ce)
    # trajectory long enough to reach the fixed point (the decrement becomes 0) and a few steps beyond
    long_traj = M.shift_decay_trace(k, 8 * steps_dom, W, guard=0, rounding=rnd)
    stuck = int(np.argmax(long_traj[1:] == long_traj[:-1]))
    assert long_traj[stuck + 1] == long_traj[stuck] and long_traj[-1] == long_traj[stuck]
    S = max(steps_dom, stuck + 4)
    Ytr = M.shift_decay_trace(k, S, W, guard=0, rounding=rnd)    # the internal register Y_t (W+1 bits)
    ytr = M.shift_decay_trace(k, S, fo, guard=g, rounding=rnd)   # the output codes y_t
    assert Ytr[S] == Ytr[S - 1]
    name = "shiftdecay_r1_fo%d_k%dg%d" % (fo, k, g) + ("_%s" % rnd if SET == "final" else "")
    v = V()
    header(v, name, "B2 shift-decay trace update datapath",
           ["Unit B2: clock-driven trace; set: Y = 2^W; decay: Y = Y - ((Y + %s) >> k) (rounding '%s')."
            % (add_t, rnd),
            "Golden model: shift_decay_trace(k=%d, steps, fo=%d, guard=%d, rounding='%s')" % (k, fo, g, rnd),
            "Role R1: tau_eff = 1/c_eff = %.2f steps (c_eff = -ln(1 - 2^-k))" % (1 / ce),
            "Fo = %d, k = %d, %s, W = %d; the stored trace has W + 1 = %d bits because the set "
            "value 2^W needs bit W." % (fo, k, g_t, W, W + 1)],
           ["Interface (trace update): y_old, set, decay -> y_new (registered), y_out (registered).",
            "y_new = set ? 2^W : decay ? y_old - ((y_old + %s) >> k) : y_old  (set has priority)." % add_t,
            "y_out = (y_old + 2^(g-1)) >> g, the output code of the trace before this update.",
            "Latency 1: y_old, set, decay in cycle t give y_new and y_out in cycle t + 1; one update per cycle.",
            "y_old must be a trace value (<= 2^W). rst_n is part of the common interface; the unit has no "
            "control state, so it is unused."],
           [])
    v("module %s (" % name)
    v("  input  wire        clk,")
    v("  /* verilator lint_off UNUSEDSIGNAL */")
    v("  input  wire        rst_n,")
    v("  /* verilator lint_on UNUSEDSIGNAL */")
    v("  input  wire [%d:0] y_old," % W)
    v("  input  wire        set,")
    v("  input  wire        decay,")
    v("  output reg  [%d:0] y_new," % W)
    v("  output reg  [%d:0]  y_out" % fo)
    v(");")
    assert (1 << W) + add_c < (1 << (W + 1))
    v("  wire [%d:0] dsum    = y_old + %s;" % (W, lit(W + 1, add_c)))
    v("  wire [%d:0] decr    = %s;   // (y_old + %s) >> k" % (W, shr_fixed("dsum", W + 1, k), add_t))
    v("  wire [%d:0] decayed = y_old - decr;" % W)
    v("  wire [%d:0] nxt     = set ? %s : (decay ? decayed : y_old);" % (W, lit(W + 1, 1 << W)))
    if g > 0:
        v("  wire [%d:0] osum    = y_old + %s;" % (W, lit(W + 1, 1 << (g - 1))))
        v("  wire [%d:0]  yo      = osum[%d:%d];   // (y_old + 2^(g-1)) >> g" % (fo, W, g))
    else:
        v("  wire [%d:0]  yo      = y_old;" % fo)
    v("  always @(posedge clk) begin")
    v("    y_new <= nxt;")
    v("    y_out <= yo;")
    v("  end")
    v("endmodule")
    # control sequence: phase A = set then decay along the whole trajectory; phase B = random set/decay/hold
    rng = random.Random(20261113 + fo)
    ctrl = [(1, 0)] + [(0, 1)] * S
    for _ in range(2 * S):
        u = rng.random()
        ctrl.append((1, 0) if u < 0.03 else (1, 1) if u < 0.05 else (0, 1) if u < 0.80 else (0, 0))
    vec = []
    s = 0                       # decays since the last set; the testbench's trace starts at Y_0 = 2^W
    for st, dc in ctrl:
        s_next = 0 if st else min(s + 1, S) if dc else s
        vec.append((st, dc, int(Ytr[s_next]), int(ytr[s])))
        s = s_next
    ent = dict(name=name, unit="shiftdecay", method="B2", form="trace update", protocol="trace", role="r1",
               c=ce, fo=fo, params=dict(k=k, guard=g, rounding=rnd, W=W),
               setting="k = 5, guard = k - 1" if rounding is None else "k = %d, guard = %d, %s" % (k, g, rnd),
               setting_short="k = 5, g = k - 1" if rounding is None else "k = %d, g = %d, %s" % (k, g, rnd),
               NB=0, W=W, latency=1, regs=dict(y_new=W + 1, y_out=fo + 1), trace_vec=vec, n_domain=steps_dom + 1,
               stuck=stuck, S=S,
               notes="trajectory t = 0 .. %d (spec-like domain 0 .. %d; fixed point from t = %d) plus %d random "
                     "set/decay/hold cycles" % (S, steps_dom, stuck, 2 * S))
    return v.text(), ent


# ----------------------------------------------------------------------------------------------------------------
# configurations
# ----------------------------------------------------------------------------------------------------------------

def c1_smallest(role, fo):
    with open(SIZING_CSV) as fh:
        for r in csv.DictReader(fh):
            if r["case"] == ROLES[role]["sizing_case"] and int(r["fo"]) == fo and r["method"] == "C1 CORDIC":
                m = int(r["config"].split()[0])
                W = int(r["config"].split("W=")[1])
                return m, W - fo
    raise KeyError((role, fo))


def b3_smallest(role, fo):
    c = ROLES[role]["c"]
    n = np.arange(domain_max(role, fo) + 1)
    ref = M.ref_exp(n, c, fo)
    for g in range(0, 9):
        if M.error_stats(M.bitprod_exp(n, c, fo, guard=g), ref)["max_abs"] <= 1:
            return g
    raise RuntimeError("B3 does not reach max |err| <= 1")


def b4_smallest(role, fo):
    """Smallest (frac_bits, guard) of B4 (table mode) with max |err| <= 1, from sizing.csv
    ("<2^F> x <W> bit table, W=<W>")."""
    with open(SIZING_CSV) as fh:
        for r in csv.DictReader(fh):
            if r["case"] == ROLES[role]["sizing_case"] and int(r["fo"]) == fo and r["method"] == "B4 2^x table":
                m = re.match(r"(\d+) x (\d+) bit table, W=(\d+)", r["config"])
                if m:
                    F = int(m.group(1)).bit_length() - 1
                    return F, int(m.group(3)) - fo
    return None


def b3_sizing_guard(role, fo):
    with open(SIZING_CSV) as fh:
        for r in csv.DictReader(fh):
            if r["case"] == ROLES[role]["sizing_case"] and int(r["fo"]) == fo and r["method"] == "B3 bit product":
                return int(r["config"].split("W=")[1]) - fo
    return None


def error_over_domain(ent):
    """max |err| of the configuration over the spec's input domain (model output vs ref_exp)."""
    if ent["protocol"] == "trace":
        k, g, rnd = ent["params"]["k"], ent["params"]["guard"], ent["params"]["rounding"]
        steps = ent["n_domain"] - 1
        y = M.shift_decay_trace(k, steps, ent["fo"], guard=g, rounding=rnd)
        return M.error_stats(y, M.ref_exp(np.arange(steps + 1), ent["c"], ent["fo"]))["max_abs"]
    n = np.arange(ent["n_domain"])
    return M.error_stats(np.asarray(ent["y"])[: ent["n_domain"]], M.ref_exp(n, ent["c"], ent["fo"]))["max_abs"]


def write_vectors(ent):
    path = os.path.join(VEC_DIR, ent["name"] + ".hex")
    lines = []
    if ent["protocol"] == "trace":
        W, fo = ent["W"], ent["fo"]
        width = 2 + (W + 1) + (fo + 1)
        nd = (width + 3) // 4
        for st, dc, yn, yo in ent["trace_vec"]:
            word = (st << (W + 1 + fo + 1 + 1)) | (dc << (W + 1 + fo + 1)) | (yn << (fo + 1)) | yo
            lines.append("%0*x" % (nd, word))
    else:
        NB, fo = ent["NB"], ent["fo"]
        yb = ent.get("YB", fo + 1)                # output bus width (fo + 1 for the exponential units)
        width = NB + yb
        nd = (width + 3) // 4
        codes = ent["n"] if "n" in ent else range(len(ent["y"]))   # default: vector i is the input code i
        for i, yv in zip(codes, ent["y"]):
            assert 0 <= i < (1 << NB) and 0 <= yv < (1 << yb), ent["name"]
            lines.append("%0*x" % (nd, (i << yb) | yv))
        if "steps" in ent:                        # data-dependent latency: the model's step count of every vector
            spath = os.path.join(VEC_DIR, ent["name"] + ".steps.hex")
            with open(spath, "w") as fh:
                fh.write("\n".join("%x" % t for t in ent["steps"]) + "\n")
            ent["vec_steps"] = os.path.relpath(spath, ROOT)
    with open(path, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    return os.path.relpath(path, ROOT), len(lines)


# ----------------------------------------------------------------------------------------------------------------
# the final unit set of the paper (--set final): roles and settings from model/sizing.py
# ----------------------------------------------------------------------------------------------------------------

# unit kind -> (module of the golden model, function, the keys of `params` that are its keyword arguments)
MODEL_CALL = {
    "lut": ("model.exp_units", "lut_exp", ()),
    "cordic_iter": ("model.exp_units", "cordic_exp", ("guard", "iters", "const_frac")),
    "cordic_unrolled": ("model.exp_units", "cordic_exp", ("guard", "iters", "const_frac")),
    "recode_iter": ("model.exp_units", "recode_exp", ("guard", "stop_bits", "max_iters", "const_frac")),
    "bitprod_iter": ("model.exp_units", "bitprod_exp", ("guard", "csd_terms", "tail_bits", "const_frac")),
    "bitprod_unrolled": ("model.exp_units", "bitprod_exp", ("guard", "csd_terms", "tail_bits", "const_frac")),
    "pow2": ("model.exp_units", "pow2_exp", ("guard", "frac_bits", "const_frac")),
    "tracemul": ("model.trace_mul", "trace_mul", ()),
}
MODEL_MODULES = {"model.exp_units": M, "model.trace_mul": TM}


def final_jobs():
    """The unit set of the paper. Every setting is the result of a search function of model/sizing.py."""
    jobs = []
    c1_text = "smallest (iterations, guard) with max error <= 1 LSB (model/sizing.py min_cordic)"
    c1_short = "smallest (min_cordic)"

    def cordic(role, fo, forms):
        kw = S.min_cordic(role, fo)
        for form in forms:
            jobs.append(gen_cordic(role, fo, kw["guard"], kw["iters"], c1_text, form, short=c1_short))

    def recode(role, fo):
        kw = S.min_recode(role, fo)
        jobs.append(gen_recode(role, fo, kw["guard"], kw["stop_bits"]))

    for fo in (4, 8, 12):                         # r1: timing kernel
        jobs.append(gen_lut("r1", fo))
        cordic("r1", fo, ("iter", "unrolled"))
        recode("r1", fo)
        g = S.min_bitprod("r1", fo)["guard"]
        for form in ("iter", "unrolled"):
            jobs.append(gen_bitprod("r1", fo, g, form))
        kw = S.min_bitprod_terms("r1", fo)
        assert kw is not None, "no shift-and-add setting with max error <= 1 for r1 Fo = %d" % fo
        jobs.append(gen_bitprod("r1", fo, kw["guard"], "unrolled", csd_terms=kw["csd_terms"]))
        kw = S.min_pow2("r1", fo)
        jobs.append(gen_pow2("r1", fo, g=kw["guard"], F=kw["frac_bits"]))
        jobs.append(gen_shiftdecay(fo, k=5, g=5, rounding="ceil"))
    jobs.append(gen_lut("r2", 2))                 # r2: weight dependence
    for fo in (4, 8):
        jobs.append(gen_lut("r2", fo))
        cordic("r2", fo, ("iter",))
        recode("r2", fo)
        jobs.append(gen_bitprod("r2", fo, S.min_bitprod("r2", fo)["guard"], "unrolled"))
    for fo in (8, 12):                            # r3: general e^-x, x in [0, 8), Fo = F
        jobs.append(gen_lut("r3", fo))
        if fo == 12:
            jobs[-1][1]["probe_only"] = True      # 32768 x 13 bit table: generated and verified, not for hardening
        cordic("r3", fo, ("iter", "unrolled"))
        recode("r3", fo)
        jobs.append(gen_bitprod("r3", fo, S.min_bitprod("r3", fo)["guard"], "iter"))
        kw = S.min_bitprod("r3", fo, tail_bits=fo // 2)
        jobs.append(gen_bitprod("r3", fo, kw["guard"], "unrolled", tail_bits=kw["tail_bits"]))
    for fo in (4, 8):                             # the trace multiplier
        jobs.append(gen_tracemul(fo))
    return jobs


def extra_jobs():
    """Extra units of the final set (--set final --extra, into rtl/gen2r): the tables with an input register, so
    that they have the same register boundary as the unrolled units (input and output register, latency 2)."""
    jobs = [gen_lut("r1", fo, inreg=True) for fo in (4, 8, 12)]
    jobs += [gen_lut("r2", fo, inreg=True) for fo in (2, 4, 8)]
    jobs.append(gen_lut("r3", 8, inreg=True))
    return jobs


def extra2_jobs():
    """Second extra set (--set final --extra2, into rtl/gen2b), added for version 2 after the review:
    the base-2 unit (a range-reduced table) in role R3 at F = 8 and 12, the smallest settings of model/sizing.py, so
    that the wide-input CORDIC is compared with a table that has the same range reduction; and a shift-decay unit
    with a register of 10 fraction bits (W = 10), the width of a trace with 6 fraction and 4 integer bits."""
    jobs = []
    for fo in (8, 12):
        kw = S.min_pow2("r3", fo)
        jobs.append(gen_pow2("r3", fo, g=kw["guard"], F=kw["frac_bits"]))
    jobs.append(gen_shiftdecay(5, k=5, g=5, rounding="ceil"))
    return jobs


def add_model_call(ent):
    """Final set: how another tool calls the golden model for any input of this module, checked on the vectors."""
    ent["YB"] = ent.get("YB", ent["fo"] + 1)
    ent["probe_only"] = bool(ent.get("probe_only", False))
    if ent["protocol"] == "trace":
        p = ent["params"]
        ent.update(model_module="model.exp_units", model_fn="shift_decay_step",
                   model_kwargs=dict(k=p["k"], rounding=p["rounding"]),
                   model_call="y_new = set ? 2^W : decay ? shift_decay_step(y_old, k, rounding) : y_old; "
                              "y_out = (y_old + 2^(guard-1)) >> guard; W = fo + guard (the manifest's W)")
        return
    mod, fn, keys = MODEL_CALL[ent["unit"]]
    kw = {key: ent["params"][key] for key in keys}
    if ent["unit"] == "pow2":
        kw["mode"] = "table"
    ent.update(model_module=mod, model_fn=fn, model_kwargs=kw,
               model_call="y = %s.%s(n, c, fo, **model_kwargs)" % (mod, fn)
                          + ("; steps: the same call with return_iters=True returns (y, steps)"
                             if "steps" in ent else ""))
    codes = np.asarray(ent["n"] if "n" in ent else np.arange(len(ent["y"])), dtype=np.int64)
    f = getattr(MODEL_MODULES[mod], fn)
    assert np.array_equal(f(codes, ent["c"], ent["fo"], **kw), np.asarray(ent["y"])), ent["name"]
    for i in (0, len(codes) // 3, len(codes) - 1):      # also one input at a time
        assert int(f(np.asarray(codes[i]), ent["c"], ent["fo"], **kw)) == ent["y"][i], (ent["name"], i)
    if "steps" in ent:
        ys, it = f(codes, ent["c"], ent["fo"], return_iters=True, **kw)
        assert np.array_equal(it, np.asarray(ent["steps"])), ent["name"]


def sha_of(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def main():
    global MODEL_SHA, SET, GEN_DIR, VEC_DIR, CSD_FORM
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--set", choices=("batch1", "final"), default="batch1",
                    help="batch1 (default): rtl/gen, tb/vec as before; final: the paper's unit set, rtl/gen2, tb/vec2")
    ap.add_argument("--gen-dir", help="output directory of the modules and manifest.json")
    ap.add_argument("--vec-dir", help="output directory of the vectors")
    ap.add_argument("--extra2", action="store_true",
                    help="with --set final: generate only the second extra set (base-2 units of role R3, a 10-bit "
                         "shift-decay unit) into rtl/gen2b and tb/vec2b")
    ap.add_argument("--extra", action="store_true",
                    help="with --set final: generate only the extra units (tables with an input register) into "
                         "rtl/gen2r and tb/vec2r; rtl/gen2 is not touched")
    ap.add_argument("--csd-form", choices=("terms", "mul"), default="terms",
                    help="shift-and-add constants as shifted additions (default) or as Y * K (for comparison only)")
    args = ap.parse_args()
    SET, CSD_FORM = args.set, args.csd_form
    if (args.extra or args.extra2) and SET != "final":
        sys.exit("--extra and --extra2 need --set final")
    if SET == "final":
        GEN_DIR, VEC_DIR = os.path.join(ROOT, "rtl", "gen2"), os.path.join(ROOT, "tb", "vec2")
    if args.extra:
        GEN_DIR, VEC_DIR = os.path.join(ROOT, "rtl", "gen2r"), os.path.join(ROOT, "tb", "vec2r")
    if args.extra2:
        GEN_DIR, VEC_DIR = os.path.join(ROOT, "rtl", "gen2b"), os.path.join(ROOT, "tb", "vec2b")
    GEN_DIR = os.path.abspath(args.gen_dir) if args.gen_dir else GEN_DIR
    VEC_DIR = os.path.abspath(args.vec_dir) if args.vec_dir else VEC_DIR
    batch1_dirs = (os.path.join(ROOT, "rtl", "gen"), os.path.join(ROOT, "tb", "vec"))
    if SET == "final" and (GEN_DIR in batch1_dirs or VEC_DIR in batch1_dirs):
        sys.exit("the final set must not be written into the batch-1 directories rtl/gen and tb/vec")
    with open(MODEL_FILE, "rb") as fh:
        MODEL_SHA = hashlib.sha256(fh.read()).hexdigest()
    os.makedirs(GEN_DIR, exist_ok=True)
    os.makedirs(VEC_DIR, exist_ok=True)
    for d, ext in ((GEN_DIR, ".v"), (VEC_DIR, ".hex")):
        for f in os.listdir(d):
            if f.endswith(ext):
                os.remove(os.path.join(d, f))
    jobs = []
    warnings = []
    for role in (ROLES if SET == "batch1" else ()):
        for fo in FOS:
            jobs.append(gen_lut(role, fo))
            m_s, g_s = c1_smallest(role, fo)
            k_def = M.cordic_constants(ROLES[role]["c"], fo, C1_GUARD_DEFAULT, None, C1_CONST_FRAC)
            c1_sets = [(m_s, g_s, "smallest (iterations, guard) with max error <= 1 LSB, from sizing.csv")]
            if (k_def["m"], C1_GUARD_DEFAULT) != (m_s, g_s):
                c1_sets.append((k_def["m"], C1_GUARD_DEFAULT, "model default (guard %d, iterations Fo + g + 1)"
                                % C1_GUARD_DEFAULT))
            else:
                warnings.append("C1 %s Fo=%d: the smallest setting equals the default" % (role, fo))
            for (m, g, setting) in c1_sets:
                for form in ("iter", "unrolled"):
                    jobs.append(gen_cordic(role, fo, g, m, setting, form))
            g3 = b3_smallest(role, fo)
            gs = b3_sizing_guard(role, fo)
            if gs != g3:
                warnings.append("B3 %s Fo=%d: smallest guard over the RTL domain is %d, sizing.csv says %s"
                                % (role, fo, g3, gs))
            for form in ("iter", "unrolled"):
                jobs.append(gen_bitprod(role, fo, g3, form))
            jobs.append(gen_pow2(role, fo))
            sm = b4_smallest(role, fo)
            if sm and sm != (fo + 1, B4_GUARD):
                jobs.append(gen_pow2(role, fo, g=sm[1], F=sm[0]))
    for fo in (FOS if SET == "batch1" else ()):
        jobs.append(gen_shiftdecay(fo))
    if SET == "final":
        jobs = extra2_jobs() if args.extra2 else extra_jobs() if args.extra else final_jobs()
        assert len({ent["name"] for _, ent in jobs}) == len(jobs)
    manifest = []
    for text, ent in jobs:
        with open(os.path.join(GEN_DIR, ent["name"] + ".v"), "w") as fh:
            fh.write(text)
        ent["vec"], ent["n_vec"] = write_vectors(ent)
        ent["flops"] = sum(ent["regs"].values())
        # the testbenches permute the vectors with i -> (37 i + 11) mod NV, a bijection only if gcd(37, NV) = 1
        assert math.gcd(37, ent["n_vec"]) == 1, ent["name"]
        if SET == "final":
            add_model_call(ent)
        ent["max_err_domain"] = 0 if ent["unit"] == "tracemul" else int(error_over_domain(ent))
        if ent["max_err_domain"] > 1:
            warnings.append("%s: max |err| over the spec domain is %d" % (ent["name"], ent["max_err_domain"]))
        ent["file"] = os.path.relpath(os.path.join(GEN_DIR, ent["name"] + ".v"), ROOT)
        for key in ("y", "trace_vec", "n", "steps"):
            ent.pop(key, None)
        manifest.append(ent)
    top = dict(model_sha256=MODEL_SHA, modules=manifest, warnings=warnings)
    if SET == "final":
        top = dict(set="final-extra2" if args.extra2 else "final-extra" if args.extra else "final",
                   model_sha256=MODEL_SHA,
                   sizing_sha256=sha_of(os.path.join(ROOT, "model", "sizing.py")),
                   trace_mul_sha256=sha_of(os.path.join(ROOT, "model", "trace_mul.py")),
                   csd_form=CSD_FORM, modules=manifest, warnings=warnings)
    with open(os.path.join(GEN_DIR, "manifest.json"), "w") as fh:
        json.dump(top, fh, indent=1)
    print("generated %d modules in %s, vectors in %s" % (len(manifest), os.path.relpath(GEN_DIR, ROOT),
                                                         os.path.relpath(VEC_DIR, ROOT)))
    for w in warnings:
        print("WARNING:", w)


MODEL_SHA = ""

if __name__ == "__main__":
    main()
