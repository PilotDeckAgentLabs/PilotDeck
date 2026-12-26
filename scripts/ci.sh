#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
case "$(uname -s)" in
    MINGW*|MSYS*) default_python=python ;;
    *) default_python=python3 ;;
esac
export PYTHONUTF8=1
exec "${PILOTDECK_PYTHON:-$default_python}" -B scripts/ci.py "$@"
