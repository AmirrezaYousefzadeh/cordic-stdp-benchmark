#!/usr/bin/env python3
"""Runs every generated unit (rtl/gen/manifest.json) against its golden-model vectors with Icarus Verilog, lints it
with Verilator, checks that the testbenches can fail (mutation self-test), and writes results/rtl/VERIFY.md and
results/rtl/verify.json. Exit status 1 on any mismatch, compile error, lint warning or self-test failure.

Called by tb/run_all.sh after rtl/gen_units.py. Light: about a minute on one core, one process at a time.
Build products (compiled simulations, logs) go to $RTL_BUILD_DIR, or to a temporary directory that is removed.

Options: --manifest FILE (default rtl/gen/manifest.json) and --out DIR (default results/rtl) select another unit
set; tb/run_all2.sh uses them for the final set (rtl/gen2/manifest.json -> results/rtl2). --only NAME ... runs a
subset (no report is written then).
"""
import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OSS_BIN = "/media/hardware_design_tools/oss-cad-suite-2026-10-24/bin"
IVERILOG = os.path.join(OSS_BIN, "iverilog")
VVP = os.path.join(OSS_BIN, "vvp")
VERILATOR = os.path.join(OSS_BIN, "verilator")
PINNED_ICARUS = "s20260301-664"          # Icarus 14.0 devel of the OSS CAD Suite 2026-10-24 (flow notes 1)
TB = {"pipe": "tb_pipe", "iter": "tb_iter", "trace": "tb_trace"}


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def tool_versions():
    iv = run([IVERILOG, "-V"]).stdout.splitlines()[0].strip()
    vl = run([VERILATOR, "--version"]).stdout.strip()
    if PINNED_ICARUS not in iv:
        sys.exit("unexpected Icarus version: %s (pinned %s)" % (iv, PINNED_ICARUS))
    return dict(icarus=iv, verilator=vl)


def tb_of(ent):
    """The testbench of a module: by protocol, unless the manifest names one (tb_iterv: data-dependent latency)."""
    return ent.get("tb") or TB[ent["protocol"]]


def defines(ent, vec, stepvec=None):
    d = ["-DDUT=%s" % ent["name"], '-DVEC="%s"' % vec]
    if ent["protocol"] == "trace":
        d += ["-DFO=%d" % ent["fo"], "-DW=%d" % ent["W"], "-DNV=%d" % ent["n_vec"]]
    else:
        # the testbenches' y bus is FO + 1 bits wide: the output bus width YB of the manifest when it has one
        d += ["-DFO=%d" % (ent.get("YB", ent["fo"] + 1) - 1), "-DNB=%d" % ent["NB"], "-DNV=%d" % ent["n_vec"]]
        if tb_of(ent) == "tb_iterv":
            d += ['-DSTEPVEC="%s"' % (stepvec or os.path.join(ROOT, ent["vec_steps"])),
                  "-DSB=%d" % max(1, int(ent["steps_max_all"]).bit_length() + 1),
                  "-DLOVH=%d" % ent["latency_overhead"]]
        else:
            d += ["-DLAT=%d" % ent["latency"]]
    return d


def simulate(ent, build, vec, stepvec=None):
    """Compile and run one module; returns (passed, summary line, full log)."""
    tb = tb_of(ent)
    out = os.path.join(build, ent["name"] + ".vvp")
    comp = run([IVERILOG, "-g2005", "-Wall", "-Wno-timescale", "-s", tb, "-o", out] + defines(ent, vec, stepvec)
               + [os.path.join(ROOT, "tb", tb + ".v"), os.path.join(ROOT, ent["file"])])
    log = "$ iverilog ...\n" + comp.stdout + comp.stderr
    if comp.returncode != 0:
        return False, "compile error", log
    warn = [ln for ln in (comp.stdout + comp.stderr).splitlines() if "warning" in ln.lower()]
    sim = run([VVP, "-n", out])
    log += "$ vvp ...\n" + sim.stdout + sim.stderr
    lines = [ln for ln in sim.stdout.splitlines() if ln.startswith(("PASS", "FAIL"))]
    summary = lines[-1] if lines else "no PASS/FAIL line"
    passed = sim.returncode == 0 and summary.startswith("PASS") and not warn
    if warn:
        summary += " (compiler warnings: %d)" % len(warn)
    return passed, summary, log


def lint(ent):
    """Verilator -Wall. Allowed: 'Bits of signal are not used' (low product bits below the binary point and
    rounding LSBs are discarded on purpose). Anything else (a wholly unused signal, width, latch, case, ...)
    fails. Returns (ok, number of discarded-bit notes, other messages)."""
    r = run([VERILATOR, "--lint-only", "-Wall", "-Wno-fatal", "--top-module", ent["name"],
             os.path.join(ROOT, ent["file"])])
    msgs = [ln for ln in (r.stdout + r.stderr).splitlines() if ln.startswith("%")]
    notes = [ln for ln in msgs if ln.startswith("%Warning-UNUSEDSIGNAL") and "Bits of signal are not used" in ln]
    other = [ln for ln in msgs if ln not in notes]
    return (r.returncode == 0 and not other), len(notes), other


def mutate(ent, build, steps=False):
    """Flip the least significant bit of one expected value; the testbench must then fail. steps=True: add one to
    one expected step count (latency) instead, with the expected values untouched."""
    with open(os.path.join(ROOT, ent["vec_steps" if steps else "vec"])) as fh:
        lines = fh.read().split()
    k = len(lines) // 3
    width = len(lines[k])
    lines[k] = "%0*x" % (width, (int(lines[k], 16) + 1) if steps else (int(lines[k], 16) ^ 1))
    path = os.path.join(build, ent["name"] + ("_mutant_steps.hex" if steps else "_mutant.hex"))
    with open(path, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    if steps:
        passed, summary, _ = simulate(ent, build, os.path.join(ROOT, ent["vec"]), path)
    else:
        passed, summary, _ = simulate(ent, build, path)
    return not passed, summary


def params_text(ent):
    p = ent["params"]
    if ent["method"] == "C1":
        return "m=%d, g=%d, W=%d" % (p["iters"], p["guard"], p["W"])
    if ent["method"] == "B3":
        return "g=%d, W=%d, b=%d" % (p["guard"], p["W"], p["b"])
    if ent["method"] == "B4":
        return "F=%d, g=%d, W=%d" % (p["frac_bits"], p["guard"], p["W"])
    if ent["method"] == "B2":
        return "k=%d, g=%d, W=%d, %s" % (p["k"], p["guard"], p["W"], p["rounding"])
    if ent["method"] == "C2":
        return "g=%d, stop_bits=%d, W=%d" % (p["guard"], p["stop_bits"], p["W"])
    if ent["method"] == "C3":
        return "g=%d, W=%d, b=%d" % (p["guard"], p["W"], p["b"]) + (
            ", csd_terms=%d" % p["csd_terms"] if p["csd_terms"] is not None else "") + (
            ", tail_bits=%d" % p["tail_bits"] if p["tail_bits"] else "")
    if ent["method"] == "MUL":
        return "X %d bits, e %d bits" % (ent["fo"] + p["int_bits"], ent["fo"] + 1)
    return "-"


def latency_text(ent):
    if ent.get("variable_latency"):
        return "steps + %d: %d .. %d, avg %.2f" % (ent["latency_overhead"], ent["latency_min"], ent["latency_max"],
                                                  ent["latency_avg"])
    return "%d" % ent["latency"]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--manifest", default=os.path.join(ROOT, "rtl", "gen", "manifest.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "rtl"))
    ap.add_argument("--only", nargs="*", help="simulate only these modules (substring match); no report is written")
    args = ap.parse_args()
    man = json.load(open(args.manifest))
    if args.only:
        man["modules"] = [e for e in man["modules"] if any(o in e["name"] for o in args.only)]
    versions = tool_versions()
    build = os.environ.get("RTL_BUILD_DIR")
    tmp = None
    if not build:
        tmp = tempfile.mkdtemp(prefix="cordic_rtl_sim_")
        build = tmp
    os.makedirs(build, exist_ok=True)
    rows, fails = [], 0
    try:
        for ent in man["modules"]:
            ok, summary, log = simulate(ent, build, os.path.join(ROOT, ent["vec"]))
            lok, lnotes, lmsgs = lint(ent)
            status = "pass" if ok else "FAIL"
            print("%-36s %-4s %s%s" % (ent["name"], status, summary, "" if lok else "  LINT: %d messages" % len(lmsgs)))
            if not ok:
                print(log)
            if not lok:
                print("\n".join(lmsgs))
            fails += (not ok) + (not lok)
            rows.append(dict(name=ent["name"], method=ent["method"], form=ent["form"], role=ent["role"],
                             fo=ent["fo"], params=params_text(ent), setting=ent["setting_short"], sim=status,
                             summary=summary, lint=("clean (%d)" % lnotes) if lok else "FAIL (%d)" % len(lmsgs),
                             n_vec=ent["n_vec"], n_domain=ent["n_domain"], latency=ent["latency"],
                             max_err=ent["max_err_domain"], protocol=ent["protocol"]))
            if str(man.get("set", "")).startswith("final"):
                rows[-1].update(latency_text=latency_text(ent), probe_only=ent["probe_only"], tb=tb_of(ent),
                                notes=ent.get("notes", ""))
                if ent.get("variable_latency"):       # the latencies the testbench saw: phases A and B together
                    f = dict(kv.split("=") for kv in summary.split() if "=" in kv)
                    if ok and (int(f["min"]) != ent["steps_min_all"] + ent["latency_overhead"]
                               or int(f["max"]) != ent["latency"]
                               or int(f["sum"]) != 2 * (ent["steps_sum_all"] + ent["n_vec"] * ent["latency_overhead"])):
                        ok, status = False, "FAIL"
                        rows[-1].update(sim="FAIL", summary=summary + " (latency totals differ from the manifest)")
                        print("%-36s FAIL latency totals differ from the manifest: %s" % (ent["name"], summary))
                        fails += 1
        # mutation self-test: one module per testbench must fail on a corrupted vector
        mut = []
        for tbn in ("tb_pipe", "tb_iter", "tb_trace", "tb_iterv"):
            ent = next((e for e in man["modules"] if tb_of(e) == tbn), None)
            if ent is None:                          # batch 1 has no tb_iterv module; --only may leave none
                continue
            for steps in ((False, True) if tbn == "tb_iterv" else (False,)):
                caught, summary = mutate(ent, build, steps)
                what = tbn + (" (one step count + 1)" if steps else "")
                mut.append(dict(tb=what, module=ent["name"], caught=caught, summary=summary))
                print("self-test %-8s on %-32s %s (%s)" % (what, ent["name"], "caught" if caught else "MISSED",
                                                           summary))
                fails += not caught
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    if args.only:
        print("%d modules, %d failures (subset: no report written)" % (len(rows), fails))
        sys.exit(1 if fails else 0)
    if str(man.get("set", "")).startswith("final"):
        write_report_final(man, rows, mut, versions, fails, args.out, os.path.relpath(args.manifest, ROOT))
    else:
        write_report(man, rows, mut, versions, fails, args.out)
    print("%d modules, %d failures" % (len(rows), fails))
    sys.exit(1 if fails else 0)


def write_report(man, rows, mut, versions, fails, out):
    os.makedirs(out, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(os.path.join(out, "verify.json"), "w") as fh:
        json.dump(dict(date=stamp, tools=versions, model_sha256=man["model_sha256"], modules=rows, self_test=mut,
                       failures=fails), fh, indent=1)
    L = []
    L.append("# RTL verification of the batch-1 exponential units")
    L.append("")
    L.append("Generated by `tb/run_all.sh` (`tb/run_sims.py`) on %s. Overall: **%s** (%d modules, %d failures)."
             % (stamp, "PASS" if fails == 0 else "FAIL", len(rows), fails))
    L.append("")
    L.append("- RTL: `rtl/gen/*.v` from `rtl/gen_units.py`; golden model `model/exp_units.py` (sha256 `%s`)."
             % man["model_sha256"])
    L.append("- Tools: %s; %s (lint `--lint-only -Wall`)." % (versions["icarus"], versions["verilator"]))
    L.append("- Lint: 'clean (n)' means no Verilator message except n notes 'Bits of signal are not used' "
             "(product bits below the binary point and rounding LSBs, discarded on purpose); any other message "
             "(a wholly unused signal, width, latch, case, ...) fails the run.")
    L.append("- Every module is simulated through its real handshake against vectors computed by the golden model "
             "(`tb/vec/<module>.hex`), bit-exact (4-state compare) on every result, every cycle checked:")
    L.append("  - single-cycle and unrolled units (`tb/tb_pipe.v`): out_valid exactly `latency` cycles after "
             "in_valid, y on every valid output, y held while out_valid = 0; all vectors back to back, then all "
             "again in a permuted order with random idle cycles (random n while in_valid = 0); no output from "
             "inputs given during reset;")
    L.append("  - iterative units (`tb/tb_iter.v`): busy = 1 and done = 0 for cycles 1 .. latency-1 after start, "
             "done = 1 for exactly one cycle at `latency` with busy = 0 and the right y, y held until the next "
             "start; back to back (start in the done cycle), then permuted with 0-3 idle cycles and random start "
             "pulses and random n while busy (ignored); start during reset ignored;")
    L.append("  - shift-decay trace (`tb/tb_trace.v`): the testbench holds the trace and writes y_new back every "
             "cycle: set, then decay along the whole trajectory to its fixed point and beyond, then random "
             "set/decay/hold cycles; y_new (W+1 bits) and y_out checked every cycle.")
    L.append("- Vectors: R1, the whole input bus n = 0 .. 2^NB - 1 (it contains the spec's domain 0 .. "
             "ceil((Fo+2) ln2 / c), whose size is the column 'domain'; a saturating time-difference counter can "
             "present any code, and beyond the domain the model gives 0). R2, the spec's domain n = 0 .. 256 "
             "(weight codes; 257 .. 511 cannot occur, their outputs are unspecified and no unit spends logic on "
             "them). Each vector is applied twice (two phases), so 'results' = 2 x vectors.")
    L.append("- Latency in clock cycles: inputs (or start) given in cycle t give the result (out_valid, or done) "
             "in cycle t + latency. Iterative units: one result every `latency` cycles; the others: one result "
             "per cycle.")
    L.append("- max |err|: the model's error against `ref_exp` over the spec domain (for information; the RTL "
             "equals the model, so it has the same error).")
    L.append("- Mutation self-test (a testbench must fail when one expected bit is flipped): " +
             "; ".join("%s on `%s`: %s" % (m["tb"], m["module"], "caught" if m["caught"] else "**missed**")
                       for m in mut) + ".")
    L.append("")
    L.append("| module | method, form | role | Fo | parameters | setting | sim | vectors (domain) | results "
             "| latency (cycles) | lint | max \\|err\\| |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        res = r["summary"].split("results_checked=")[1].split()[0] if "results_checked=" in r["summary"] else "-"
        L.append("| `%s` | %s %s | %s | %d | %s | %s | %s | %d (%d) | %s | %d | %s | %d |"
                 % (r["name"], r["method"], r["form"], r["role"].upper(), r["fo"], r["params"], r["setting"],
                    r["sim"], r["n_vec"], r["n_domain"], res, r["latency"], r["lint"], r["max_err"]))
    L.append("")
    L.append("For `shiftdecay` the vectors are cycles of the trace (set/decay/hold), 'domain' is the number of "
             "steps t = 0 .. ceil((Fo+2) ln2 / c_eff) (the R1 domain with the unit's own c_eff), and the latency "
             "is that of one trace update.")
    if man.get("warnings"):
        L.append("")
        L.append("Generator warnings: " + "; ".join(man["warnings"]))
    with open(os.path.join(out, "VERIFY.md"), "w") as fh:
        fh.write("\n".join(L) + "\n")


def write_report_final(man, rows, mut, versions, fails, out, manifest):
    """VERIFY.md and verify.json of the final unit set (rtl/gen2)."""
    os.makedirs(out, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(os.path.join(out, "verify.json"), "w") as fh:
        json.dump(dict(date=stamp, tools=versions, model_sha256=man["model_sha256"], manifest=manifest, modules=rows,
                       self_test=mut, failures=fails), fh, indent=1)
    gen = os.path.dirname(manifest)
    L = ["# RTL verification of the final unit set (`%s`)" % gen, ""]
    L.append("Generated by `tb/run_all2.sh` (`tb/run_sims.py --manifest %s`) on %s. Overall: **%s** (%d modules, "
             "%d failures)." % (manifest, stamp, "PASS" if fails == 0 else "FAIL", len(rows), fails))
    L.append("")
    L.append("- RTL: `%s/*.v` from `rtl/gen_units.py --set final`; golden models `model/exp_units.py` (sha256 `%s`) "
             "and `model/trace_mul.py` (sha256 `%s`); roles, input domains and unit settings from `model/sizing.py` "
             "(sha256 `%s`)." % (gen, man["model_sha256"][:16], man["trace_mul_sha256"][:16],
                                 man["sizing_sha256"][:16]))
    L.append("- Tools: %s; %s (lint `--lint-only -Wall`)." % (versions["icarus"], versions["verilator"]))
    L.append("- Lint: 'clean (n)' means no Verilator message except n notes 'Bits of signal are not used' "
             "(product bits below the binary point and rounding LSBs, discarded on purpose); any other message "
             "fails the run.")
    L.append("- Every module is simulated through its real handshake against vectors computed by the golden model "
             "(`tb/vec2/<module>.hex`), bit-exact (4-state compare) on every result, every cycle checked. Each "
             "vector is applied twice (in order and back to back, then permuted with random idle cycles), so "
             "'results' = 2 x vectors.")
    L.append("  - `tb/tb_pipe.v` (single-cycle and unrolled units, `tracemul`): out_valid exactly `latency` cycles "
             "after in_valid, y on every valid output, y held otherwise.")
    L.append("  - `tb/tb_iter.v` (iterative units with a fixed latency): busy = 1 and done = 0 until the stated "
             "latency, then done = 1 for one cycle with busy = 0 and the right y; y held; start pulses while busy "
             "ignored.")
    L.append("  - `tb/tb_iterv.v` (`recode_iter`, data-dependent latency): the same protocol, with the latency of "
             "every operation required to be exactly (the model's step count of that input, "
             "`tb/vec2/<module>.steps.hex` from `recode_exp(..., return_iters=True)`) + 1. The runner also "
             "compares the smallest, largest and summed latency that the testbench saw with the manifest.")
    L.append("  - `tb/tb_trace.v` (`shiftdecay`): the testbench holds the trace and writes y_new back every cycle: "
             "set, decay along the whole trajectory down to 0 and beyond, then random set/decay/hold cycles.")
    L.append("- Vectors and exactness domains: r1 and r3, every code of the input bus (for r1 the bus is wider "
             "than the role's domain 0 .. ceil((Fo+2) ln2 / c), whose size is the column 'domain'; the model "
             "defines every code). r2: the weight codes 0 .. 256 (257 .. 511 cannot occur; outputs unspecified). "
             "`tracemul`: n = {X, e} with e = 0 .. 2^Fo (larger e are not exponential codes; outputs "
             "unspecified): every pair at Fo = 4, corners and a random sample at Fo = 8.")
    L.append("- Latency in clock cycles from the inputs (or start) to the result (out_valid, or done). "
             "`recode_iter`: steps + 1, shown as minimum .. maximum and the average over the role's domain "
             "(every code equally likely).")
    L.append("- max |err|: the model's error against `ref_exp` over the role's domain (the RTL equals the model). "
             "`tracemul` is an exactly rounded product (0).")
    L.append("- Mutation self-test (a testbench must fail when one expected value is changed): " +
             "; ".join("%s on `%s`: %s" % (m["tb"], m["module"], "caught" if m["caught"] else "**missed**")
                       for m in mut) + ".")
    L.append("")
    L.append("| module | method, form | role | Fo | parameters | sim | vectors (domain) | results | latency "
             "(cycles) | lint | max \\|err\\| |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        res = r["summary"].split("results_checked=")[1].split()[0] if "results_checked=" in r["summary"] else "-"
        L.append("| `%s`%s | %s %s | %s | %d | %s | %s | %d (%d) | %s | %s | %s | %d |"
                 % (r["name"], " (probe only)" if r["probe_only"] else "", r["method"], r["form"], r["role"].upper(),
                    r["fo"], r["params"], r["sim"], r["n_vec"], r["n_domain"], res, r["latency_text"], r["lint"],
                    r["max_err"]))
    L.append("")
    L.append("For `shiftdecay` the vectors are cycles of the trace (set/decay/hold), 'domain' is the number of "
             "steps t = 0 .. ceil((Fo+2) ln2 / c_eff), and max |err| is against e^(-t c_eff), c_eff = -ln(1 - 2^-k). "
             "'probe only': generated and verified, not meant for hardening.")
    if man.get("warnings"):
        L.append("")
        L.append("Generator warnings: " + "; ".join(man["warnings"]))
    with open(os.path.join(out, "VERIFY.md"), "w") as fh:
        fh.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
