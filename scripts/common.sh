# Shared setup for the start scripts. Source this; do not run it.
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  echo "source this file from convert.sh, serve.sh, or dash.sh" >&2
  exit 1
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

xfm_load_env() {
  local file="${XFM_ENV:-$ROOT/scripts/env}"
  if [[ -f "$file" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "$file"
    set +a
  fi
}

# Command-line flags override scripts/env and the environment.
xfm_parse() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --raw) XFM_RAW=$2; shift 2 ;;
      --out|--crates|--records) XFM_CRATES=$2; shift 2 ;;
      --output|--run) XFM_RUN=$2; shift 2 ;;
      --reader) XFM_READER=$2; shift 2 ;;
      --study) XFM_STUDY=$2; shift 2 ;;
      --sample-sheet) XFM_SAMPLE_SHEET=$2; shift 2 ;;
      --layout) XFM_LAYOUT=$2; shift 2 ;;
      --stable) XFM_STABLE=$2; shift 2 ;;
      --interval) XFM_INTERVAL=$2; shift 2 ;;
      --once) XFM_ONCE=1; shift ;;
      --follow) XFM_ONCE=0; shift ;;
      --auth) XFM_AUTH=$2; shift 2 ;;
      --host) XFM_HOST=$2; shift 2 ;;
      --port) XFM_PORT=$2; shift 2 ;;
      --origin) XFM_ORIGIN=$2; shift 2 ;;
      --on-error) XFM_ON_ERROR=$2; shift 2 ;;
      --server) XFM_SERVER=$2; shift 2 ;;
      --dash-host) XFM_DASH_HOST=$2; shift 2 ;;
      --dash-port) XFM_DASH_PORT=$2; shift 2 ;;
      --token-file) XFM_TOKEN_FILE=$2; shift 2 ;;
      *)
        echo "unknown option: $1" >&2
        exit 1
        ;;
    esac
  done
}

xfm_need() {
  local name=$1
  if [[ -z "${!name:-}" ]]; then
    echo "$name is not set. Put it in scripts/env (see scripts/env.example) or pass the matching flag." >&2
    exit 1
  fi
}

xfm_port_free() {
  local port=$1
  if ss -ltn 2>/dev/null | awk '{print $4}' | grep -Eq ":${port}$"; then
    echo "port ${port} is already in use. Pick another with --port or XFM_PORT." >&2
    exit 1
  fi
}
