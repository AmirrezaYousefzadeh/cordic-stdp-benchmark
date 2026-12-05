"""Izhikevich neuron with forward Euler in three arithmetics: float64, fixed point with the exact square, fixed point
with the CORDIC square (model/mult_units.py, specs/mult_units.md). Only the square differs between the two
fixed-point variants. Run and report: neuron/run_izh.py -> results/neuron/RESULTS.md.

Model (Izhikevich 2003): v' = 0.04 v^2 + 5 v + 140 - u + I, u' = a (b v - u); when v >= 30: v <- c, u <- u + d.
One step (dt = 2^-3 ms), the same order of operations in every arithmetic:
    z     = square(v[n])
    v_new = v[n] + dt (0.04 z + 5 v[n] + 140 - u[n] + I[n])
    u_new = u[n] + dt a (b v[n] - u[n])                      (the old v, as Eq. 11 of Heidarpur 2019)
    if v_new >= 30:  spike at step n;  v[n+1] = c;  u[n+1] = u_new + d;  the recorded sample is 30
    else:            v[n+1] = v_new;   u[n+1] = u_new;       the recorded sample is v_new
Start: v = -65, u = b v. Input: I = 0 for the first 100 ms (800 steps), then I = 10. 8000 steps = 1 s.

Fixed point (word Q8.F for v and u, F = 8 or 16; S = 2^F):
  - v, u, I, 140, c, d, 30 are integer codes (value * S). 5 v is exact (4 v + v). dt is a shift by 3.
  - 0.04, a and b are binary fractions with P = 24 fraction bits, K = floor(const * 2^P + 1/2), applied by an exact
    integer multiplication (in hardware: a shift-and-add sum over the non-zero bits of K). Their relative error is
    below 1e-6.
  - Every partial sum is kept at full precision, and each state update is quantised once, to nearest (half up):
        dv = (K04 z + ((5 v + 140 S - u + I) << P) + 2^(P+2)) >> (P + 3)
        du = (KA (KB v - (u << P)) + 2^(2P+2)) >> (2P + 3)
    rounding="floor" drops the two half-LSB constants (for the sensitivity statement only).
  - The square z is a Q16.F code from the unit under test: exact (M2/M3: (v v) >> F) or CORDIC (M1).
"""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from model import mult_units as MU  # noqa: E402

DT_SHIFT = 3                 # dt = 2^-3 ms
DT_MS = 2.0 ** -DT_SHIFT
T_STEPS = 8000               # 1 s
I_ON_STEP = 800              # the current step, at 100 ms
I_AMP = 10
V_START = -65
V_PEAK = 30
CONST_FRAC = 24              # P

# Izhikevich 2003, Fig. 2: regular spiking, intrinsically bursting, chattering, fast spiking, low-threshold spiking
PATTERNS = {
    "RS": dict(a=0.02, b=0.2, c=-65, d=8),
    "IB": dict(a=0.02, b=0.2, c=-55, d=4),
    "CH": dict(a=0.02, b=0.2, c=-50, d=2),
    "FS": dict(a=0.1, b=0.2, c=-65, d=2),
    "LTS": dict(a=0.02, b=0.25, c=-65, d=2),
}
PATTERN_NAMES = {"RS": "regular spiking", "IB": "intrinsically bursting", "CH": "chattering", "FS": "fast spiking",
                 "LTS": "low-threshold spiking"}


def const_code(value, frac=CONST_FRAC):
    """floor(value * 2^frac + 1/2)."""
    return int(np.floor(value * 2.0 ** frac + 0.5))


def cordic_sq_scalar(vc, f, n_frac, k=MU.K_PAPER, tie="gt"):
    """M1 on one Python integer (the same steps as MU.cordic_sq; every run checks its operands against MU)."""
    x, z = vc, 0
    for i in range(-k, n_frac + 1):
        t = vc << -i if i <= 0 else vc >> i
        if x > 0 or (tie == "ge" and x == 0):
            x -= 1 << (f - i)
            z += t
        else:
            x += 1 << (f - i)
            z -= t
    return z


def cordic_sq_float_scalar(x, n_frac, k=MU.K_PAPER):
    """Fig. 1 of the paper on one float (the same steps as MU.cordic_sq_float)."""
    y, z = x, 0.0
    for i in range(-k, n_frac + 1):
        s = 2.0 ** (-i)
        if x > 0:
            x -= s
            z += y * s
        else:
            x += s
            z -= y * s
    return z


def run_float(p, n_frac=None, steps=T_STEPS, i_amp=I_AMP, i_on=I_ON_STEP, dt=DT_MS):
    """float64 run. n_frac = None: the exact square (the reference); otherwise the float CORDIC square.
    Returns dict(v: recorded samples, spikes: step indices, operands: the v that entered the square)."""
    a, b, c, d = p["a"], p["b"], float(p["c"]), float(p["d"])
    v = float(V_START)
    u = b * v
    trace = np.empty(steps)
    ops = np.empty(steps)
    sq = np.empty(steps)
    spikes = []
    for n in range(steps):
        z = v * v if n_frac is None else cordic_sq_float_scalar(v, n_frac)
        ops[n], sq[n] = v, z
        cur = float(i_amp) if n >= i_on else 0.0
        v_new = v + dt * (0.04 * z + 5.0 * v + 140.0 - u + cur)
        u_new = u + dt * a * (b * v - u)
        if v_new >= V_PEAK:
            spikes.append(n)
            trace[n] = float(V_PEAK)
            v, u = c, u_new + d
        else:
            trace[n] = v_new
            v, u = v_new, u_new
    if n_frac is not None:
        assert np.array_equal(MU.cordic_sq_float(ops, n_frac), sq), "scalar float CORDIC differs from the model"
    return dict(v=trace, spikes=spikes, operands=ops)


def run_fixed(p, f, n_frac=None, tie="gt", rounding="round", const_frac=CONST_FRAC, steps=T_STEPS, i_amp=I_AMP,
              i_on=I_ON_STEP):
    """Fixed-point run in Q8.f. n_frac = None: the exact square (M2/M3); otherwise M1 with n_frac.
    Returns dict(v: recorded samples as floats, spikes, operands: the v codes that entered the square unit)."""
    S, P = 1 << f, const_frac
    k04, ka, kb = const_code(0.04, P), const_code(p["a"], P), const_code(p["b"], P)
    half_v = (1 << (P + DT_SHIFT - 1)) if rounding == "round" else 0
    half_u = (1 << (2 * P + DT_SHIFT - 1)) if rounding == "round" else 0
    if rounding not in ("round", "floor"):
        raise ValueError(rounding)
    cc, dc, peak, c140, ic = p["c"] * S, p["d"] * S, V_PEAK * S, 140 * S, i_amp * S
    lim = 1 << (f + 7)
    vc = V_START * S
    uc = (kb * vc + (1 << (P - 1))) >> P
    trace = np.empty(steps)
    ops = np.empty(steps, dtype=np.int64)
    sq = np.empty(steps, dtype=np.int64)
    spikes = []
    for n in range(steps):
        z = (vc * vc) >> f if n_frac is None else cordic_sq_scalar(vc, f, n_frac, tie=tie)
        ops[n], sq[n] = vc, z
        cur = ic if n >= i_on else 0
        dv = (k04 * z + ((5 * vc + c140 - uc + cur) << P) + half_v) >> (P + DT_SHIFT)
        du = (ka * (kb * vc - (uc << P)) + half_u) >> (2 * P + DT_SHIFT)
        v_new, u_new = vc + dv, uc + du
        if v_new >= peak:
            spikes.append(n)
            trace[n] = float(V_PEAK)
            v_new, u_new = cc, u_new + dc
        else:
            trace[n] = v_new / S
        if not (-lim <= v_new < lim and -lim <= u_new < lim):
            raise OverflowError("state leaves Q8.%d at step %d: v = %g, u = %g" % (f, n, v_new / S, u_new / S))
        vc, uc = v_new, u_new
    ref = MU.exact_sq(ops, f) if n_frac is None else MU.cordic_sq(ops, f, n_frac, tie=tie)
    assert np.array_equal(ref, sq), "scalar square differs from model/mult_units.py"
    if n_frac is None:
        assert np.array_equal(MU.seq_sq(ops, f), sq) and np.array_equal(MU.comb_sq(ops, f), sq)
    return dict(v=trace, spikes=spikes, operands=ops)


def metrics(ref, cand, dt=DT_MS):
    """Metrics of a run against a reference run (both from run_float / run_fixed).
      spikes, spikes_ref  spike counts in the whole run
      errt_pct            the paper's ERRT (Eq. 5, p. 2653): |dtc - dto| / dto * 100, dt = t_s2 - t_s1 (first two
                          spikes of each run)
      isi_err_pct         mean of |ISI_c - ISI_o| / ISI_o * 100 over the intervals both runs have (paired by index)
      last_shift_ms       spike time of the candidate minus the reference, for the last spike both runs have
      first_shift_ms      the same for the first spike
      nrmsd_pct           the paper's NRMSD (Eqs. 6-7, pp. 2653-2654): the first spikes are aligned, the window is
                          floor(dto / 2) samples from the first spike, RMS(vc - vo) / (max vo - min vo) in it, * 100
      nrmsd_1s_pct        Eqs. 6-7 on the whole second, without aligning
    None where a run has too few spikes."""
    so, sc = ref["spikes"], cand["spikes"]
    out = dict(spikes=len(sc), spikes_ref=len(so), errt_pct=None, isi_err_pct=None, last_shift_ms=None,
               first_shift_ms=None, nrmsd_pct=None)
    m = min(len(so), len(sc))
    if m >= 1:
        out["first_shift_ms"] = (sc[0] - so[0]) * dt
        out["last_shift_ms"] = (sc[m - 1] - so[m - 1]) * dt
    if m >= 2:
        dto, dtc = so[1] - so[0], sc[1] - sc[0]
        out["errt_pct"] = abs(dtc - dto) / dto * 100.0
        io, ic = np.diff(so[:m]), np.diff(sc[:m])
        out["isi_err_pct"] = float(np.mean(np.abs(ic - io) / io) * 100.0)
        j = np.arange(dto // 2 + 1)
        if sc[0] + j[-1] < len(cand["v"]):
            vo, vc = ref["v"][so[0] + j], cand["v"][sc[0] + j]
            out["nrmsd_pct"] = float(np.sqrt(np.mean((vc - vo) ** 2)) / (vo.max() - vo.min()) * 100.0)
    out["nrmsd_1s_pct"] = float(np.sqrt(np.mean((cand["v"] - ref["v"]) ** 2)) /
                                (ref["v"].max() - ref["v"].min()) * 100.0)
    return out
