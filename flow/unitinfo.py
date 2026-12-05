#!/usr/bin/env python3
"""Shell variables of one unit from its manifest entry, for the flow scripts (eval "$(unitinfo.py <module> --manifest M)").

Usage: unitinfo.py <module> --manifest M
       unitinfo.py --list --manifest M        the module names to harden, one per line (entries marked probe_only
                                              are left out)
Prints TOP, PROTOCOL, ROLE, RTL_FILE, TB_TOP, TB_FILE, TB_DEFS (the testbench's defines), ENTRY_SHA (sha256 of the
manifest entry: c, parameters, widths, files) and MANIFEST_SHA. The testbenches take the output width as FO + 1, so
FO is defined as YB - 1 when the entry states an output width YB. A protocol without a testbench in TESTBENCH stops
with an error: a new protocol needs an entry here, a testbench in flow/tb and a sequence generator in flow/stim.py.
"""
import argparse
import hashlib
import json
import os
import shlex
import sys

FLOW = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(FLOW)


def yb(e):
    return int(e.get("YB") or e["fo"] + 1)


def defs_pipe(e):
    return ["-DNB=%d" % e["NB"], "-DFO=%d" % (yb(e) - 1), "-DLAT=%d" % e["latency"]]


def defs_iter(e):
    lat = e.get("latency_max") or e.get("latency")       # the bound of the wait for done
    lat = lat if isinstance(lat, int) and not isinstance(lat, bool) and lat > 0 else 60
    return ["-DNB=%d" % e["NB"], "-DFO=%d" % (yb(e) - 1), "-DMAXLAT=%d" % (4 * lat + 8)]


def defs_trace(e):
    return ["-DW=%d" % e["W"], "-DFO=%d" % (yb(e) - 1)]


TESTBENCH = {"pipe": ("tb_gl_pipe", defs_pipe), "iter": ("tb_gl_iter", defs_iter), "trace": ("tb_gl_trace", defs_trace)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("module", nargs="?")
    ap.add_argument("--manifest", default=os.environ.get("MANIFEST"), required=not os.environ.get("MANIFEST"))
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    man = json.load(open(a.manifest))
    if a.list:
        print("\n".join(e["name"] for e in man["modules"] if not e.get("probe_only")))
        return
    ents = [e for e in man["modules"] if e["name"] == a.module]
    if len(ents) != 1:
        sys.exit("unitinfo: %d entries named %s in %s" % (len(ents), a.module, a.manifest))
    e = ents[0]
    if e.get("probe_only"):
        sys.exit("unitinfo: %s is marked probe_only in %s: not hardened" % (a.module, a.manifest))
    if e["protocol"] not in TESTBENCH:
        sys.exit("unitinfo: no testbench for protocol '%s' (module %s)" % (e["protocol"], e["name"]))
    tb, defs = TESTBENCH[e["protocol"]]
    out = {"TOP": e["name"], "PROTOCOL": e["protocol"], "ROLE": e["role"],
           "RTL_FILE": os.path.join(ROOT, e["file"]),
           "TB_TOP": tb, "TB_FILE": os.path.join(FLOW, "tb", tb + ".v"),
           "TB_DEFS": " ".join(["-DDUT=%s" % e["name"]] + defs(e)),
           "ENTRY_SHA": hashlib.sha256(json.dumps(e, sort_keys=True).encode()).hexdigest()[:16],
           "MANIFEST_SHA": hashlib.sha256(open(a.manifest, "rb").read()).hexdigest()[:16],
           "MANIFEST": os.path.abspath(a.manifest)}
    for k, v in out.items():
        print("%s=%s" % (k, shlex.quote(v)))


if __name__ == "__main__":
    main()
