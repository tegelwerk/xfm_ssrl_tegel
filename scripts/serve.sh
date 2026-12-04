#!/usr/bin/env bash
# Stage the crates and serve them. Leaves the process in the foreground.
# Config: scripts/env. Overrides: --records --output --port --host --auth --origin
set -euo pipefail
source "$(dirname "$0")/common.sh"
xfm_load_env
xfm_parse "$@"

XFM_AUTH="${XFM_AUTH:-dev}"
XFM_HOST="${XFM_HOST:-127.0.0.1}"
XFM_PORT="${XFM_PORT:-8000}"
XFM_ON_ERROR="${XFM_ON_ERROR:-skip}"

xfm_need XFM_CRATES
xfm_need XFM_RUN
if [[ ! -d "$XFM_CRATES" ]]; then
  echo "crates directory not found: $XFM_CRATES" >&2
  exit 1
fi
mkdir -p "$XFM_RUN"
xfm_port_free "$XFM_PORT"

args=(
  tegel-xfm
  --auth "$XFM_AUTH"
  --records "$XFM_CRATES"
  --output "$XFM_RUN"
  --host "$XFM_HOST"
  --port "$XFM_PORT"
  --on-error "$XFM_ON_ERROR"
)
if [[ -n "${XFM_ORIGIN:-}" ]]; then
  args+=(--origin "$XFM_ORIGIN")
fi

cd "$ROOT"
echo "serving $XFM_CRATES on http://${XFM_HOST}:${XFM_PORT} (catalog $XFM_RUN)"
exec uv run "${args[@]}"
