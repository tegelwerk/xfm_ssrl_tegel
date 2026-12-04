#!/usr/bin/env bash
# Dashboard against a data server that has already written its token.
# Config: scripts/env. Overrides: --server --dash-port --dash-host --token-file
set -euo pipefail
source "$(dirname "$0")/common.sh"
xfm_load_env
xfm_parse "$@"

XFM_HOST="${XFM_HOST:-127.0.0.1}"
XFM_PORT="${XFM_PORT:-8000}"
XFM_DASH_HOST="${XFM_DASH_HOST:-127.0.0.1}"
XFM_DASH_PORT="${XFM_DASH_PORT:-8001}"
if [[ -z "${XFM_SERVER:-}" ]]; then
  if [[ -n "${XFM_ORIGIN:-}" ]]; then
    XFM_SERVER="$XFM_ORIGIN"
  else
    XFM_SERVER="http://${XFM_HOST}:${XFM_PORT}"
  fi
fi
XFM_TOKEN_FILE="${XFM_TOKEN_FILE:-${XFM_RUN:-}/token}"

if [[ -z "$XFM_TOKEN_FILE" || "$XFM_TOKEN_FILE" == "/token" ]]; then
  echo "XFM_RUN or --token-file is required (the data server writes <run>/token)." >&2
  exit 1
fi
if [[ ! -f "$XFM_TOKEN_FILE" ]]; then
  echo "token not found: $XFM_TOKEN_FILE" >&2
  echo "start ./scripts/serve.sh first and wait for the token file." >&2
  exit 1
fi
xfm_port_free "$XFM_DASH_PORT"

cd "$ROOT"
echo "dashboard on http://${XFM_DASH_HOST}:${XFM_DASH_PORT} -> $XFM_SERVER"
exec uv run tegel-xfm-dash \
  --server "$XFM_SERVER" \
  --token-file "$XFM_TOKEN_FILE" \
  --host "$XFM_DASH_HOST" \
  --port "$XFM_DASH_PORT"
