#!/usr/bin/env bash
# Regenerate every number, table and figure from the repository, then build the PDF with tectonic.
# Usage: paper/build.sh [--skip-tests]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="${KST_REPO:-$(cd "$HERE/.." && pwd)}"
python3 "$REPO/scripts/final_numbers.py" --out "$HERE/gen" "$@"
cd "$HERE" && tectonic -Z continue-on-errors final-report.tex 2>&1 | grep -E "warning: .*(undefined|Overfull|multiply)|error" || true
if command -v pdfinfo >/dev/null; then pdfinfo final-report.pdf | grep Pages; fi
