#!/usr/bin/env bash
# Convert a raw directory into scan crates.
# Config: scripts/env. Overrides: --raw --out --reader --study --stable --once --follow
set -euo pipefail
source "$(dirname "$0")/common.sh"
xfm_load_env
xfm_parse "$@"

XFM_READER="${XFM_READER:-ssrl}"
XFM_LAYOUT="${XFM_LAYOUT:-tree}"
XFM_STABLE="${XFM_STABLE:-0}"
XFM_INTERVAL="${XFM_INTERVAL:-30}"
XFM_ONCE="${XFM_ONCE:-1}"

xfm_need XFM_RAW
xfm_need XFM_CRATES
if [[ ! -d "$XFM_RAW" ]]; then
  echo "raw directory not found: $XFM_RAW" >&2
  exit 1
fi
mkdir -p "$XFM_CRATES"

args=(
  xfm-etl watch "$XFM_RAW"
  --reader "$XFM_READER"
  --out "$XFM_CRATES"
  --layout "$XFM_LAYOUT"
  --stable "$XFM_STABLE"
  --interval "$XFM_INTERVAL"
)
if [[ -n "${XFM_STUDY:-}" ]]; then
  args+=(--study "$XFM_STUDY")
fi
if [[ -n "${XFM_SAMPLE_SHEET:-}" ]]; then
  args+=(--sample-sheet "$XFM_SAMPLE_SHEET")
fi
if [[ "$XFM_ONCE" == 1 ]]; then
  args+=(--once)
fi

cd "$ROOT"
echo "converting $XFM_RAW -> $XFM_CRATES (reader $XFM_READER)"
exec uv run "${args[@]}"
