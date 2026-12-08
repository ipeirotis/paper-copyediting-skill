#!/usr/bin/env bash
# Full pipeline for one paper and one rewriter model, as used for the 10-paper run.
# Usage: TNP_WORK=work ./run_paper.sh <paper key> <rewriter: carbon|neon|gpt|gemini|claude>
# Expects $TNP_WORK/src/<paper>/ (unpacked arXiv source) and $TNP_WORK/flat/<paper>_original.tex,
# both written by ../fetch_originals.py.
set -euo pipefail
P=$1; M=$2
W="$(cd "${TNP_WORK:-work}" && pwd)"; export TNP_WORK="$W"
S="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
D="$W/src/$P"; R="$W/rewrites"
mkdir -p "$R" "$W/plain"
compile() { # $1 = file stem in $R; compiles inside the paper's source folder with its .bbl
  cp "$R/$1.tex" "$D/"
  b=$(find "$D" -maxdepth 1 -name '*.bbl' | head -1)
  if [ -n "$b" ]; then cp "$b" "$D/$1.bbl"; fi
  (cd "$D"; for _ in 1 2; do timeout 180 pdflatex -interaction=nonstopmode "$1.tex" >/dev/null 2>&1 || true; done; echo "[$1] compile errors: $(grep -c '^!' "$1.log" || true)")
}
O="$W/flat/${P}_original.tex"
[ -f "$R/${P}_$M.tex" ] || python3 "$S/rewrite.py" "$M" "$O" "$R/${P}_$M.tex"
compile "${P}_$M"
python3 "$S/council.py" "$P" "$O" "$R/${P}_$M.tex" "$M"
[ -f "$R/${P}_${M}_post.tex" ] || python3 "$S/fix.py" "$P" "$M" "$O" "$R/${P}_$M.tex" "$R/${P}_${M}_post.tex"
COUNCIL_MODELS=claude python3 "$S/council.py" "$P" "$O" "$R/${P}_${M}_post.tex" "${M}_post"
[ -f "$R/${P}_${M}_post2.tex" ] || python3 "$S/fix.py" "$P" "${M}_post" "$O" "$R/${P}_${M}_post.tex" "$R/${P}_${M}_post2.tex"
compile "${P}_${M}_post2"
[ -f "$W/plain/${P}_original.txt" ] || python3 "$S/to_plain.py" "$O" "$W/plain/${P}_original.txt"
python3 "$S/to_plain.py" "$R/${P}_$M.tex" "$W/plain/${P}_$M.txt"
python3 "$S/to_plain.py" "$R/${P}_${M}_post2.tex" "$W/plain/${P}_${M}_post2.txt"
PAPERS=$P VARIANTS=${M}_post2 python3 "$S/judge.py"
