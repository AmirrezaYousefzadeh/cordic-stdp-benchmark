#!/usr/bin/env python3
"""Collect results/hw/<module>/summary.json into results/hw/SUMMARY.md and results/hw/summary.csv (one row per module).

Usage: collect.py [--manifest M ...] [--results results/hw] [--out-name SUMMARY]
With --manifest (repeatable) the rows follow the manifest's order and a module without a summary is listed as missing;
without it every summary found is listed.
"""
import argparse
import csv
import glob
import json
import os

FLOW = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(FLOW)

CSV_COLS = [
    ("tag", lambda s: s.get("tag")), ("manifest", lambda s: s.get("manifest")), ("c", lambda s: s.get("c")),
    ("module", lambda s: s["module"]), ("unit", lambda s: s["unit"]), ("method", lambda s: s["method"]),
    ("form", lambda s: s["form"]), ("protocol", lambda s: s["protocol"]), ("role", lambda s: s["role"]),
    ("fo", lambda s: s["fo"]), ("params", lambda s: json.dumps(s["params"], sort_keys=True)),
    ("latency_cycles", lambda s: s["latency_cycles"]),
    ("utilisation_pct", lambda s: s["hardening"]["utilisation_pct"]),
    ("hold_margin_ns", lambda s: s["hardening"]["hold_margin_ns"]),
    ("attempts", lambda s: len(s["hardening"]["attempts"])),
    ("die_area_um2", lambda s: s["area"]["die_area_um2"]), ("core_area_um2", lambda s: s["area"]["core_area_um2"]),
    ("cell_area_um2", lambda s: s["area"]["cell_area_um2"]), ("cells", lambda s: s["area"]["cells"]),
    ("flip_flops", lambda s: s["area"]["flip_flops"]),
    ("flip_flops_declared_in_rtl", lambda s: s["area"].get("flip_flops_declared_in_rtl")),
    ("flow_inserted_cells", lambda s: s["area"]["flow_inserted_cells"]),
    ("clock_buffers", lambda s: s["area"]["clock_buffers"]), ("hold_buffers", lambda s: s["area"]["hold_buffers"]),
    ("repair_buffers", lambda s: s["area"]["repair_buffers"]),
    ("synth_cells", lambda s: s["area"]["after_synthesis"]["cells"]),
    ("synth_area_um2", lambda s: s["area"]["after_synthesis"]["area_um2"]),
    ("wire_length_um", lambda s: s["area"]["wire_length_um"]),
    ("worst_setup_ns", lambda s: s["timing"]["worst_setup_ns"]), ("worst_hold_ns", lambda s: s["timing"]["worst_hold_ns"]),
    ("min_period_tt_ns", lambda s: s["timing"]["min_period_tt_ns"]), ("fmax_tt_MHz", lambda s: s["timing"]["fmax_tt_MHz"]),
    ("min_period_ss_max_ns", lambda s: s["timing"]["min_period_ss_max_ns"]),
    ("M_operations", lambda s: s["energy"]["M_operations"]), ("T_cycles", lambda s: s["energy"]["T_cycles"]),
    ("cycles_per_op", lambda s: s["energy"]["cycles_per_op"]),
    ("P_active_internal_uW", lambda s: s["energy"]["P_active_uW"]["internal"]),
    ("P_active_switching_uW", lambda s: s["energy"]["P_active_uW"]["switching"]),
    ("P_active_leakage_uW", lambda s: s["energy"]["P_active_uW"]["leakage"]),
    ("E_dyn_per_op_pJ", lambda s: s["energy"]["E_dyn_per_op_pJ"]),
    ("E_dyn_per_op_above_idle_pJ", lambda s: s["energy"]["E_dyn_per_op_above_idle_pJ"]),
    ("P_idle_dyn_uW", lambda s: s["energy"]["P_idle_dyn_uW"]),
    ("E_idle_dyn_per_cycle_pJ", lambda s: s["energy"]["E_idle_dyn_per_cycle_pJ"]),
    ("P_leak_nW", lambda s: s["energy"]["P_leak_nW"]),
    ("P_leak_without_decaps_nW", lambda s: s["energy"]["P_leak_without_decaps_nW"]),
    ("E_output_load_per_op_pJ", lambda s: s["energy"]["E_output_load_per_op_pJ"]),
    ("P_clock_buffers_active_uW", lambda s: s["energy"]["by_class_active_uW"].get("clock_buffers", {}).get("dynamic", 0)),
    ("P_flip_flops_active_uW", lambda s: s["energy"]["by_class_active_uW"].get("flip_flops", {}).get("dynamic", 0)),
    ("P_logic_active_uW", lambda s: s["energy"]["by_class_active_uW"].get("logic", {}).get("dynamic", 0)),
    ("P_hold_buffers_active_uW", lambda s: s["energy"]["by_class_active_uW"].get("hold_buffers", {}).get("dynamic", 0)),
    ("P_repair_buffers_active_uW", lambda s: s["energy"]["by_class_active_uW"].get("repair_buffers", {}).get("dynamic", 0)),
    ("all_checks_pass", lambda s: s["all_checks_pass"]), ("notes", lambda s: "; ".join(s.get("notes") or [])),
    ("checklist_failed", lambda s: "; ".join(s["checklist_failed"])),
    ("harden_seconds", lambda s: s["run"]["harden_seconds"]), ("measure_seconds", lambda s: s["run"]["measure_seconds"]),
    ("librelane_peak_rss_gb", lambda s: s["hardening"]["librelane_peak_rss_gb"]),
    ("flow_notes_commit", lambda s: s["flow_notes_commit"]),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--manifest", action="append", default=[])
    ap.add_argument("--tag", required=True, help="the unit set: results/hw/<tag>/")
    ap.add_argument("--results", default=None)
    ap.add_argument("--out-name", default="SUMMARY")
    a = ap.parse_args()
    a.results = a.results or os.path.join(ROOT, "results", "hw", a.tag)
    found = {os.path.basename(os.path.dirname(f)): f for f in glob.glob(os.path.join(a.results, "*", "summary.json"))}
    if a.manifest:
        names = [e["name"] for man in a.manifest for e in json.load(open(man))["modules"] if not e.get("probe_only")]
    else:
        names = sorted(found)
    rows, missing = [], []
    for n in names:
        if n in found:
            rows.append(json.load(open(found[n])))
        else:
            missing.append(n)
    if not rows:
        raise SystemExit("collect: no summary.json under %s" % a.results)
    # one unit set per table: the sets reuse module names with other constants
    mixed = sorted({(s.get("tag"), s.get("manifest"), s.get("manifest_sha256")) for s in rows})
    if len(mixed) != 1 or mixed[0][0] != a.tag:
        raise SystemExit("collect: the summaries under %s are not of one tag and one manifest version: %s\n"
                         "(run the stale units again with flow/submit_manifest.sh; an accepted hardening is reused)"
                         % (a.results, mixed))
    # one flow setting per table: every compared unit is hardened under the same rule
    per_unit = ("FP_CORE_UTIL", "PL_TARGET_DENSITY_PCT", "PL_RESIZER_HOLD_SLACK_MARGIN")
    sig = {json.dumps({k: v for k, v in s["hardening"]["settings"].items() if k not in per_unit}, sort_keys=True) for s in rows}
    if len(sig) != 1:
        keys = sorted({k for s in rows for k, v in s["hardening"]["settings"].items()
                       if k not in per_unit and v != rows[0]["hardening"]["settings"].get(k)})
        raise SystemExit("collect: the units under %s were hardened with different settings (%s): run the stale ones again"
                         % (a.results, ", ".join(keys)))
    with open(os.path.join(a.results, "summary.csv" if a.out_name == "SUMMARY" else a.out_name.lower() + ".csv"), "w", newline="") as fh:
        wr = csv.writer(fh)
        wr.writerow([c for c, _ in CSV_COLS])
        for s in rows:
            wr.writerow([f(s) for _, f in CSV_COLS])
    v, st = rows[0]["versions"], rows[0]["hardening"]["settings"]
    L = ["# Post-layout results of the arithmetic units (sky130, LibreLane)", "",
         "Unit set `%s`: manifest `%s` (sha256 `%s`). Written by `flow/collect.py` from "
         "`results/hw/%s/<module>/summary.json` (%d modules%s). Full numbers: `summary.csv`; every checklist row of a "
         "unit: its `summary.json`. How the numbers are made: `flow/README.md`."
         % (a.tag, rows[0]["manifest"], rows[0]["manifest_sha256"][:12], a.tag, len(rows),
            ", %d without a result" % len(missing) if missing else ""), "",
         "- Tools: %s, OpenROAD `%s`, OpenSTA %s, %s, %s; flow_notes tools of commit `%s`."
         % (v["librelane"], v["openroad"][:7], v["opensta"], v["pdk"][:17], v["icarus"].replace("Icarus Verilog version ", "Icarus "),
            rows[0]["flow_notes_commit"][:7]),
         "- Hardening: clock %s ns for every unit, LibreLane's default SDC (port delays %s %% of the period, clock "
         "uncertainty %s ns for setup and hold, derating %s %%, output load %s fF), utilisation ladder 50/40/30/20 %%, "
         "hold margin %s ns after CTS raised only if hold fails, design repair after global routing, no port buffers, "
         "no diodes, decap-free fill, drive-1 "
         "cells in synthesis (remedy A), no delay cells as buffers (remedy B), `%s` at the clock root."
         % (st["CLOCK_PERIOD"], st["IO_DELAY_CONSTRAINT"], st["CLOCK_UNCERTAINTY_CONSTRAINT"], st["TIME_DERATING_CONSTRAINT"],
            st["OUTPUT_CAP_LOAD"], st["PL_RESIZER_HOLD_SLACK_MARGIN"], st["CTS_ROOT_BUFFER"].replace("sky130_fd_sc_hd__", "")),
         "- Sign-off: setup and hold at all 9 corners (tt, ss, ff x nominal, minimum, maximum parasitics); the table "
         "gives the worst of the 9.",
         "- Area: standard cells of the routed netlist without fill, tap, decap (endcap) and diode cells. "
         "\"flow\" = cells the flow inserted: clock buffers / hold buffers / other buffers.",
         "- min period: tt 1.8 V 25 C, nominal parasitics, the unit's own slowest path (ports without external delay).",
         "- Energy: tt 1.8 V 25 C, 10 MHz. E/op = (internal + switching power of the active window) x T / M, with "
         "M operations back to back in T cycles. \"above idle\" = the same minus the idle dynamic power over those "
         "cycles (the idle power is the clock network and the flip-flops' clock pins: what clock gating would remove). "
         "Leakage is given apart. The ports carry no external load in the power analysis.",
         "- Trace units (shiftdecay): the operation is one decay update; the set cycles inside the window are charged "
         "to the decays.", "",
         "| module | method, form | role (c) | Fo | util % (hold margin ns) | cells | cell area µm² | FF | flow (clk/hold/other) "
         "| worst setup / hold ns | min period ns (fmax MHz) | latency | cycles/op | E/op pJ | above idle pJ "
         "| idle dyn µW | leak nW | checklist |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in rows:
        ar, t, e, h = s["area"], s["timing"], s["energy"], s["hardening"]
        chk = "pass" if s["all_checks_pass"] else "**FAIL**: " + "; ".join(s["checklist_failed"])
        if s["all_checks_pass"] and s["checklist_open"]:
            chk += " (%d open)" % len(s["checklist_open"])
        if s.get("notes"):
            chk += "; note: " + "; ".join(s["notes"])
        L.append("| `%s` | %s %s | %s | %s | %d (%s) | %d | %.0f | %d | %d (%d/%d/%d) | %.2f / %.3f | %.2f (%.0f) | %s | %.3f "
                 "| %.3f | %.3f | %.2f | %.2f | %s |"
                 % (s["module"], s["method"], s["form"], "%s (%s)" % (str(s["role"]).upper(), "%.5g" % s["c"] if s.get("c") else "-"), s["fo"], h["utilisation_pct"],
                    h["hold_margin_ns"], ar["cells"], ar["cell_area_um2"], ar["flip_flops"], ar["flow_inserted_cells"],
                    ar["clock_buffers"], ar["hold_buffers"], ar["repair_buffers"], t["worst_setup_ns"], t["worst_hold_ns"],
                    t["min_period_tt_ns"], t["fmax_tt_MHz"], s["latency_cycles"], e["cycles_per_op"], e["E_dyn_per_op_pJ"],
                    e["E_dyn_per_op_above_idle_pJ"], e["P_idle_dyn_uW"], e["P_leak_nW"], chk))
    if missing:
        L += ["", "Without a result: " + ", ".join("`%s`" % n for n in missing)]
    open(os.path.join(a.results, a.out_name + ".md"), "w").write("\n".join(L) + "\n")
    print("collect: %d modules -> %s/%s.md and summary.csv%s" % (len(rows), a.results, a.out_name,
                                                               "; missing: %d" % len(missing) if missing else ""))


if __name__ == "__main__":
    main()
