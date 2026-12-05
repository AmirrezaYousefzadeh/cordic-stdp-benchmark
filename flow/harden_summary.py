#!/usr/bin/env python3
"""Summary of an accepted hardening (flow/harden_unit.sh calls it): <work dir>/harden.json with the stamp, the
accepted utilisation and hold margin, every attempt, the 9-corner sign-off, the settings that matter, LibreLane's
metrics, run time and peak memory of the LibreLane steps (their *.process_stats.json).
Usage: harden_summary.py <work dir> <stamp> <seconds> <flow/tools>"""

import glob, json, os, re, sys
work, stamp, seconds, tools = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]


def to_bytes(v):
    """LibreLane writes memory as a string such as '13MiB'."""
    m = re.fullmatch(r"([0-9.]+)\s*([KMGT]?)i?B?", str(v).strip())
    return float(m.group(1)) * 1024 ** " KMGT".index(m.group(2) or " ") if m else 0.0


run = os.path.realpath(f"{work}/runs/accepted")
m = json.load(open(f"{run}/final/metrics.json"))
so = json.load(open(f"{run}/signoff/signoff.json"))
ladder = json.load(open(f"{work}/ladder.json"))
res = json.load(open(f"{run}/resolved.json"))
peak, step_seconds = 0, {}
for f in glob.glob(f"{run}/*/*.process_stats.json"):
    try:
        st = json.load(open(f))
        peak = max(peak, to_bytes(st.get("peak_resources", {}).get("memory_rss", 0)))
    except (OSError, ValueError):
        pass
for f in sorted(glob.glob(f"{run}/*/runtime.txt")):
    step_seconds[os.path.basename(os.path.dirname(f))] = open(f).read().strip()
keep = ("CLOCK_PERIOD", "FP_CORE_UTIL", "PL_TARGET_DENSITY_PCT", "PL_RESIZER_HOLD_SLACK_MARGIN",
        "GRT_RESIZER_HOLD_SLACK_MARGIN", "PL_RESIZER_SETUP_SLACK_MARGIN", "OUTPUT_CAP_LOAD", "CLOCK_UNCERTAINTY_CONSTRAINT",
        "CLOCK_TRANSITION_CONSTRAINT", "TIME_DERATING_CONSTRAINT", "IO_DELAY_CONSTRAINT", "MAX_TRANSITION_CONSTRAINT",
        "MAX_FANOUT_CONSTRAINT", "MAX_CAPACITANCE_CONSTRAINT", "SYNTH_DRIVING_CELL", "SYNTH_STRATEGY",
        "SYNTH_EXCLUDED_CELL_FILE", "PNR_EXCLUDED_CELL_FILE", "EXTRA_EXCLUDED_CELLS", "DECAP_CELLS", "FILL_CELLS",
        "ENDCAP_CELL", "WELLTAP_CELL", "CTS_ROOT_BUFFER", "CTS_CLK_BUFFERS", "CTS_APPLY_NDR", "DIODE_ON_PORTS",
        "DESIGN_REPAIR_BUFFER_INPUT_PORTS", "DESIGN_REPAIR_BUFFER_OUTPUT_PORTS", "RUN_ANTENNA_REPAIR",
        "DRT_ANTENNA_REPAIR_ITERS", "RUN_HEURISTIC_DIODE_INSERTION", "GRT_ALLOW_CONGESTION", "RUN_POST_GRT_RESIZER_TIMING",
        "RUN_POST_GRT_DESIGN_REPAIR", "GRT_DESIGN_REPAIR_MAX_SLEW_PCT", "DESIGN_REPAIR_MAX_SLEW_PCT", "PL_TIMING_DRIVEN", "STA_CORNERS", "DEFAULT_CORNER", "PNR_SDC_FILE",
        "SIGNOFF_SDC_FILE", "FP_ASPECT_RATIO", "PDN_VPITCH", "PDN_HPITCH", "PDN_VOFFSET", "PDN_HOFFSET",
        "PDN_MULTILAYER", "RT_MAX_LAYER", "GPL_CELL_PADDING", "DPL_CELL_PADDING")
summary = {
    "stamp": stamp, "run": run, "accepted_tag": ladder["accepted_tag"],
    "accepted_utilisation_pct": ladder["accepted_utilisation_pct"],
    "accepted_hold_margin_ns": res.get("PL_RESIZER_HOLD_SLACK_MARGIN"),
    "attempts": ladder["attempts"], "pythonhashseed": ladder.get("pythonhashseed"),
    "librelane": ladder.get("librelane"), "pdk": ladder.get("pdk"),
    "seconds": seconds, "librelane_peak_rss_gb": round(peak / 2**30, 3), "step_runtime": step_seconds,
    "signoff": {"setup_ws_ns": so["setup_ws_ns"], "hold_ws_ns": so["hold_ws_ns"], "corners": so["corners"]},
    "settings": {k: res.get(k) for k in keep},
    "metrics": {k: v for k, v in m.items()},
    "flow_notes_tools": open(os.path.join(tools, "COMMIT")).read().splitlines()[1],
}
json.dump(summary, open(f"{work}/harden.json", "w"), indent=1)
print(f"harden: accepted {ladder['accepted_tag']} (utilisation {ladder['accepted_utilisation_pct']} %, hold margin "
      f"{summary['accepted_hold_margin_ns']} ns), worst setup {so['setup_ws_ns']:.3f} ns, worst hold "
      f"{so['hold_ws_ns']:.3f} ns over 9 corners, {seconds} s, peak {summary['librelane_peak_rss_gb']} GB")
