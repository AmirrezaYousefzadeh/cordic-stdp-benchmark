# Paths, pinned versions and helpers of the CORDIC hardware flow (sourced by every script in flow/).
# The versions are pinned to the dated or versioned directories (sky130 notes 1): a change of the installation's
# defaults does not move this project's numbers. check_versions stops when an installed tool differs from its pin.
FLOW="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$FLOW/.." && pwd)"
TOOLS="$FLOW/tools"                                   # unmodified copies of flow_notes/tools (tools/COMMIT)
LIBRELANE="${LIBRELANE:-/media/hardware_design_tools/librelane-3.0.16}"
PDK_ROOT="${PDK_ROOT:-/media/pdk/sky130_8afc834}"
PDK="${PDK:-sky130A}"
OSSCAD="${OSSCAD:-/media/hardware_design_tools/oss-cad-suite-2026-10-24}"
FLOW_NOTES="${FLOW_NOTES:-/media/amir/flow_notes}"
PIN_LIBRELANE="LibreLane v3.0.16"
PIN_PDK="open_pdks 8afc8346a57fe1ab7934ba5a6056ea8b43078e71"
PIN_ICARUS="s20260301-664"
PIN_OPENSTA="2.7.0"
PIN_OPENROAD="dcf36133a369abc8f3c5e5738cd4d82e4903c0e0"
PIN_YOSYS="Yosys 0.62"
LIB="sky130_fd_sc_hd"
LIBDIR="$PDK_ROOT/$PDK/libs.ref/$LIB/lib"
MODELS="$PDK_ROOT/$PDK/libs.ref/$LIB/verilog"
PY="$ROOT/.venv/bin/python"
THREADS="${JOBQ_THREADS:-2}"
CLOCK_NS="${CLOCK_NS:-100}"                           # 10 MHz for every unit
TAG="${TAG:-untagged}"                                # one tag per manifest: its runs and results never mix with another's
RUNS="${RUNS:-$FLOW/runs/$TAG}"                       # large run directories (not in git)
RESULTS="${RESULTS:-$ROOT/results/hw/$TAG}"
MANIFEST="${MANIFEST:-}"                              # given on the command line of run_unit.sh / submit_manifest.sh
export PATH="$OSSCAD/bin:$PATH"
export PYTHONPYCACHEPREFIX="${TMPDIR:-/tmp}/cordic_flow_pycache"
# LibreLane hands OpenROAD its excluded-cell list in the order of a Python set, and OpenROAD breaks ties by it
# (sky130 notes 11): a fixed hash seed makes reruns in the same directory repeatable
export PYTHONHASHSEED="${PYTHONHASHSEED:-0}"
source /nix/var/nix/profiles/default/etc/profile.d/nix-daemon.sh

in_librelane() {   # run a command inside LibreLane's Nix environment (OpenROAD, OpenSTA and Yosys of the flow)
  nice -n 19 nix --extra-experimental-features "nix-command flakes" develop --accept-flake-config "$LIBRELANE" -c "$@"
}

check_versions() { # [out.json]: stop unless every tool and the PDK are the pinned ones; optionally write them as JSON
  local iv src inside problems="" nixlog="${1:+$1.nix.log}"
  nixlog="${nixlog:-${TMPDIR:-/tmp}/cordic_flow_nix.$$.log}"
  iv=$("$OSSCAD/bin/iverilog" -V 2>&1 | sed -n 1p)        # sed reads to the end: no SIGPIPE under pipefail
  src=$(head -n 1 "$PDK_ROOT/$PDK/SOURCES")
  inside=$(in_librelane bash -c 'python3 -m librelane --version | sed -n 1p; sta -version | sed -n 1p;
                                 openroad -version | sed -n 1p; yosys -V | sed -n 1p' 2> "$nixlog" | grep -v '^$')
  # only stdout is parsed: several nix processes at once print "SQLite database ... is busy" and "waiting for another
  # Nix process" on stderr, which is kept in <out>.nix.log
  [[ "$iv" == *"$PIN_ICARUS"* ]] || problems+="Icarus is '$iv', pinned $PIN_ICARUS; "
  [[ "$src" == "$PIN_PDK" ]] || problems+="PDK SOURCES is '$src', pinned '$PIN_PDK'; "
  [[ "$(sed -n 1p <<< "$inside")" == "$PIN_LIBRELANE" ]] || problems+="LibreLane is '$(sed -n 1p <<< "$inside")'; "
  [[ "$(sed -n 2p <<< "$inside")" == "$PIN_OPENSTA" ]] || problems+="OpenSTA is '$(sed -n 2p <<< "$inside")'; "
  [[ "$(sed -n 3p <<< "$inside" | tr -d ' ')" == "$PIN_OPENROAD" ]] || problems+="OpenROAD is '$(sed -n 3p <<< "$inside")'; "
  [[ "$(sed -n 4p <<< "$inside")" == "$PIN_YOSYS"* ]] || problems+="Yosys is '$(sed -n 4p <<< "$inside")'; "
  # the copied tools must still be the files of the recorded flow_notes commit
  ( cd "$TOOLS" && grep -E '^[0-9a-f]{64}  ' COMMIT | sha256sum --quiet -c - ) ||
    problems+="a file in flow/tools differs from its sha256 in flow/tools/COMMIT; "
  if [[ -n "$problems" ]]; then echo "check_versions: $problems"; return 1; fi
  if [[ $# -ge 1 ]]; then
    "$PY" - "$1" "$iv" "$src" "$inside" "$LIBRELANE" "$TOOLS/COMMIT" "$FLOW_NOTES" "$("$PY" --version 2>&1)" <<'PY'
import json, os, subprocess, sys
out, iv, src, inside, librelane, commit_file, notes, pyv = sys.argv[1:]
ins = inside.splitlines()
commit = dict(l.split(" ", 1) for l in open(commit_file).read().splitlines() if l.startswith("flow_notes_commit"))
def git(*a):
    try:
        return subprocess.run(["git", "-C", notes, *a], capture_output=True, text=True).stdout.strip()
    except OSError:
        return ""
head = git("rev-parse", "HEAD")
import numpy
json.dump({"librelane": ins[0], "librelane_path": os.path.realpath(librelane), "opensta": ins[1],
           "openroad": ins[2].strip(), "yosys_librelane": ins[3], "icarus": iv, "pdk": src,
           "python": pyv, "numpy": numpy.__version__,
           "flow_notes_commit_tools_copied_from": commit.get("flow_notes_commit"),
           "flow_notes_commit_at_run": head,
           "flow_notes_unchanged_since_copy": head == commit.get("flow_notes_commit")},
          open(out, "w"), indent=1)
PY
  fi
}
