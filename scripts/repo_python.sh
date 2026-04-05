#!/bin/zsh
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
REPO_ROOT=$(cd "$SCRIPT_DIR/.." && pwd)
VENV_PYTHON="$REPO_ROOT/food-concierge/.venv/bin/python"

export PYTHONDONTWRITEBYTECODE=1

if [[ -x "$VENV_PYTHON" ]]; then
  exec "$VENV_PYTHON" "$@"
fi

typeset -a CANDIDATES

if [[ -n "${FOOD_CONCIERGE_PYTHON:-}" ]]; then
  CANDIDATES+=("$FOOD_CONCIERGE_PYTHON")
fi

if command -v python3.11 >/dev/null 2>&1; then
  CANDIDATES+=("$(command -v python3.11)")
fi

if [[ -x "/opt/homebrew/bin/python3.11" ]]; then
  CANDIDATES+=("/opt/homebrew/bin/python3.11")
fi

if [[ -x "/usr/local/bin/python3.11" ]]; then
  CANDIDATES+=("/usr/local/bin/python3.11")
fi

if command -v python3 >/dev/null 2>&1; then
  CANDIDATES+=("$(command -v python3)")
fi

for candidate in "${CANDIDATES[@]}"; do
  [[ -x "$candidate" ]] || continue
  if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
    exec "$candidate" "$@"
  fi
done

echo "Food-consierge task tooling requires Python 3.11+ or food-concierge/.venv/bin/python." >&2
exit 1
