"""Golden model of the trace multiplier (RTL unit `tracemul`): the multiplication that applies an exponential output
code to a stored trace in an event-driven learning engine, X <- round(X e) (the trace update of the testbed before
the +1 of a new spike).

Written by the RTL agent for rtl/gen_units.py (2026-12-04); model/exp_units.py is not touched. Integer arithmetic
only (numpy int64), like the exponential units.
"""
import numpy as np

INT_BITS = 5      # integer bits of the stored trace X


def trace_mul(n, c, fo):
    """y = min((X e + 2^(fo-1)) >> fo, 2^(fo+5) - 1) for the packed input code n = {X, e}:
      X = n >> (fo + 1)      the trace, unsigned, fo fraction bits and 5 integer bits (fo + 5 bits);
      e = n mod 2^(fo + 1)   an exponential output code with fo fraction bits, 0 .. 2^fo.
    The output has the format of X (fo + 5 bits). For e <= 2^fo the limit never acts, because then y <= X. Codes
    e > 2^fo are not exponential output codes: the function is defined for them, the RTL is not required to follow
    it there. c is not used: it is an argument so that the function is called like the exponential units,
    f(n, c, fo, **kw). Returns an int64 array of the shape of n."""
    n = np.asarray(n, dtype=np.int64)
    fo = int(fo)
    X = np.right_shift(n, fo + 1)
    e = n & ((1 << (fo + 1)) - 1)
    y = np.right_shift(X * e + (1 << (fo - 1)), fo)
    return np.minimum(y, (1 << (fo + INT_BITS)) - 1).astype(np.int64).reshape(n.shape)
