#!/usr/bin/env bash
# Build the paper PDF from the Overleaf clone in paper/ without writing build products into it.
# Output: paper_build/main.pdf. The local TeX installation has no IEEEtran.bst; a copy is in paper_build/texsupport
# (Overleaf has its own).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
B="$ROOT/paper_build"
mkdir -p "$B"
cd "$ROOT/paper"
# paper/refs.bib = survey/refs.bib without the note fields (IEEEtran.bst would print "verified: crossref")
grep -v '^[[:space:]]*note[[:space:]]*=' "$ROOT/survey/refs.bib" > refs.bib
TEXINPUTS="$B/texsupport:" BSTINPUTS="$B/texsupport:" \
  latexmk -pdf -interaction=nonstopmode -halt-on-error -outdir="$B" main.tex > "$B/latexmk.log" 2>&1 \
  || { echo "build failed, see $B/latexmk.log"; grep -n -A6 "^!" "$B/main.log" | head -40; exit 1; }
pdfinfo "$B/main.pdf" | grep -E 'Pages|Page size'
echo "undefined references/citations: $(grep -cE 'undefined' "$B/main.log" || true)   overfull boxes: $(grep -c 'Overfull' "$B/main.log" || true)"
echo "missing hardware numbers: $(grep -c 'Hardware number' "$B/main.log" || true)   placeholders (??) in the text: $(pdftotext "$B/main.pdf" - | grep -c '??' || true)"
