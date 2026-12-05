#!/usr/bin/env python3
"""Read the log of one testbench run (flow/tb/tb_gl_*.v) and say whether it is valid.

Usage: simlog.py <sim.log> [-o result.json] [--expect-window] [--same-window-as other.json]
A run is valid only when the log has exactly one PASS line, no FAIL or ERROR line, no SDF annotation error
(`SDF ERROR`, `SDF WARNING`, `Unable to match ModPath`: an annotation problem leaves cells without their delays and
invalidates the activity, sky130 notes 7.1), no simulator error, and, with --expect-window, a complete power window.
--same-window-as: the window (cycles, times, operations) must equal that of another run of the same sequence (the
RTL run, whose window end the toggle counter was given).
Prints one line and exits 0 when valid, 1 otherwise.
"""
import argparse
import json
import re
import sys


def parse(path):
    text = open(path, errors="replace").read()
    lines = text.splitlines()
    res = {"log": path}
    passes = [l for l in lines if l.startswith("PASS")]
    fails = [l for l in lines if l.startswith(("FAIL", "ERROR"))]
    res["pass_line"] = passes[0] if passes else None
    res["fail_lines"] = fails[:5]
    res["sdf_errors"] = len(re.findall(r"SDF ERROR|SDF WARNING|Unable to match ModPath", text))
    res["sdf_annotated"] = bool(re.search(r"^SDF: annotated", text, re.M))
    # anything the simulator itself complains about (vvp errors and warnings start with a file name or "ERROR:")
    res["simulator_messages"] = [l for l in lines if re.search(r"(?i)\b(error|warning)\b", l)
                                 and not l.startswith(("ERROR", "FAIL"))][:5]
    m = re.search(r"^PASS records=(\d+) results_checked=(\d+) cycles=(\d+)", text, re.M)
    if m:
        res.update(records=int(m.group(1)), results_checked=int(m.group(2)), cycles=int(m.group(3)))
    m0 = re.search(r"^WINDOW_START cycle=(\d+) t_ps=(\d+)", text, re.M)
    m1 = re.search(r"^WINDOW_END cycle=(\d+) t_ps=(\d+) cycles=(\d+) ops=(\d+) sets=(\d+)", text, re.M)
    if m0 and m1:
        res["window"] = {"start_cycle": int(m0.group(1)), "start_ps": int(m0.group(2)),
                         "end_cycle": int(m1.group(1)), "end_ps": int(m1.group(2)),
                         "cycles": int(m1.group(3)), "ops": int(m1.group(4)), "sets": int(m1.group(5))}
    m = re.search(r"^LATENCY operations=(\d+) min=(\d+) max=(\d+) sum=(\d+)", text, re.M)
    if m:
        res["latency"] = {"operations": int(m.group(1)), "min": int(m.group(2)), "max": int(m.group(3)),
                          "sum": int(m.group(4))}
    m = re.search(r"^TB: clock (\d+) ns", text, re.M)
    res["clock_ns"] = int(m.group(1)) if m else None
    problems = []
    if len(passes) != 1:
        problems.append("%d PASS lines" % len(passes))
    if fails:
        problems.append("FAIL/ERROR lines: " + fails[0])
    if res["sdf_errors"]:
        problems.append("%d SDF annotation errors" % res["sdf_errors"])
    if res["simulator_messages"]:
        problems.append("simulator messages: " + res["simulator_messages"][0])
    res["problems"] = problems
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("log")
    ap.add_argument("-o", "--out")
    ap.add_argument("--expect-window", action="store_true")
    ap.add_argument("--expect-sdf", action="store_true", help="the run must have annotated an SDF")
    ap.add_argument("--same-window-as")
    a = ap.parse_args()
    res = parse(a.log)
    if a.expect_window and "window" not in res:
        res["problems"].append("no complete power window")
    if a.expect_sdf and not res["sdf_annotated"]:
        res["problems"].append("no SDF was annotated")
    if a.same_window_as:
        other = json.load(open(a.same_window_as)).get("window")
        if other != res.get("window"):
            res["problems"].append("window %s differs from %s of %s" % (res.get("window"), other, a.same_window_as))
    res["valid"] = not res["problems"]
    if a.out:
        json.dump(res, open(a.out, "w"), indent=1)
    w = res.get("window")
    print("%s: %s%s%s" % (a.log, "valid" if res["valid"] else "NOT VALID: " + "; ".join(res["problems"]),
                          ", %s results checked" % res["results_checked"] if "results_checked" in res else "",
                          ", window %d cycles, %d operations" % (w["cycles"], w["ops"]) if w else ""))
    sys.exit(0 if res["valid"] else 1)


if __name__ == "__main__":
    main()
