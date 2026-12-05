"""Roles (where an exponential unit is used) and the "smallest setting" of every unit for a role and precision.

One place for the rules, so that the network campaigns (testbed/campaigns.py, which carries an identical copy of the
search functions for the frozen campaign E6), the sizing tables (model/sweep_units.py) and the RTL generator use the
same unit settings.

Role  input code n                         c            input domain checked
r1    time steps since the last update     1/32         0 .. ceil((Fo+2) ln 2 / c)   (the trace is 0 beyond it)
r2    weight code round(256 w)             0.25/256     0 .. 256
r3    x in [0, 8) with F fraction bits     2^-F         0 .. 8 * 2^F - 1             (general e^-x; Fo = F)

"Smallest setting" = the cheapest setting with max |error| <= 1 output LSB against the exactly rounded value over
the role's input domain, searched in a fixed order per unit (see each function).
"""
import math

import numpy as np

from . import exp_units as U

ROLES = {
    "r1": dict(c=1.0 / 32.0, text="timing kernel: n = time steps since the last trace update, tau = 32 steps"),
    "r2": dict(c=0.25 / 256.0, text="weight dependence: n = weight code 0..256, beta = 0.25 (Wu et al. 2021)"),
    "r3": dict(c=None, text="general e^-x: x = n 2^-F in [0, 8), output precision Fo = F"),
}


def role_c(role, fo):
    return 2.0 ** -fo if role == "r3" else ROLES[role]["c"]


def domain(role, fo):
    """The input codes over which a unit of this role must be accurate."""
    c = role_c(role, fo)
    if role == "r1":
        return np.arange(math.ceil((fo + 2) * math.log(2) / c) + 1, dtype=np.int64)
    if role == "r2":
        return np.arange(257, dtype=np.int64)
    if role == "r3":
        return np.arange(8 << fo, dtype=np.int64)
    raise ValueError(role)


def max_err(y, n, c, fo):
    return U.error_stats(y, U.ref_exp(n, c, fo))["max_abs"]


def min_cordic(role, fo):
    """C1: fewest iterations first, then fewest guard bits (0..5)."""
    c, n = role_c(role, fo), domain(role, fo)
    for m in range(1, fo + 10):
        for g in range(0, 6):
            if max_err(U.cordic_exp(n, c, fo, guard=g, iters=m), n, c, fo) <= 1:
                return dict(guard=g, iters=m)
    raise ValueError("no C1 setting")


def min_recode(role, fo):
    """C2: fewest guard bits first (0..6), then the smallest stop_bits (Fo .. Fo+3)."""
    c, n = role_c(role, fo), domain(role, fo)
    for g in range(0, 7):
        for s in range(fo, fo + 4):
            if max_err(U.recode_exp(n, c, fo, guard=g, stop_bits=s), n, c, fo) <= 1:
                return dict(guard=g, stop_bits=s)
    raise ValueError("no C2 setting")


def min_bitprod(role, fo, tail_bits=0):
    """C3 with full-precision constants: fewest guard bits (0..6)."""
    c, n = role_c(role, fo), domain(role, fo)
    for g in range(0, 7):
        if max_err(U.bitprod_exp(n, c, fo, guard=g, tail_bits=tail_bits), n, c, fo) <= 1:
            return dict(guard=g, tail_bits=tail_bits) if tail_bits else dict(guard=g)
    raise ValueError("no C3 setting")


def min_bitprod_terms(role, fo, max_terms=8):
    """C3 with shift-and-add constants: the fewest terms per constant (then fewest guard bits) with max error <= 1.
    Returns None if no setting with at most max_terms terms reaches it."""
    c, n = role_c(role, fo), domain(role, fo)
    for t in range(1, max_terms + 1):
        for g in range(0, 7):
            if max_err(U.bitprod_exp(n, c, fo, guard=g, csd_terms=t), n, c, fo) <= 1:
                return dict(guard=g, csd_terms=t)
    return None


def min_pow2(role, fo):
    """B4 with a fraction table: fewest fraction bits first, then fewest guard bits."""
    c, n = role_c(role, fo), domain(role, fo)
    for F in range(1, fo + 4):
        for g in range(0, 6):
            if max_err(U.pow2_exp(n, c, fo, guard=g, frac_bits=F), n, c, fo) <= 1:
                return dict(guard=g, frac_bits=F)
    raise ValueError("no B4 setting")


def lut_entries(role, fo):
    """Number of non-zero entries of the exactly rounded table."""
    c, n = role_c(role, fo), domain(role, fo)
    return int(np.count_nonzero(U.ref_exp(n, c, fo)))


def spec(name, kw):
    """The unit spec string of testbed/run_dc.py for a setting dictionary."""
    return name + (":" + ",".join(f"{k}={v}" for k, v in kw.items()) if kw else "")
