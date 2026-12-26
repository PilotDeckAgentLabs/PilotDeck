#!/usr/bin/env bash
# Read-only probe on the target host. Fail if an old service still answers.
set -euo pipefail
root=${PILOTDECK_HOME:-/opt/pilotdeck}
port=${PILOTDECK_HEALTH_PORT:-8689}
revision=${1:?Expected a Git revision}
unit=pilotdeck.service
[[ "$revision" =~ ^[0-9a-f]{40}$ && "$port" =~ ^[0-9]{1,5}$ ]] || exit 2
[[ "$root" == /* && "$root" != / ]] || exit 2
(( 10#$port >= 1 && 10#$port <= 65535 )) || exit 2
release=$(readlink -f "$root/current")
[[ "$release" == "$root/releases/"* && "$(<"$release/REVISION")" == "$revision" ]] || {
    echo "Active release does not match the approved revision" >&2
    exit 1
}
systemctl is-active --quiet "$unit"
pid=$(systemctl show -p MainPID --value "$unit")
[[ "$pid" =~ ^[1-9][0-9]*$ && "$(readlink -f "/proc/$pid/cwd")" == "$release" ]] || {
    echo "Service process is not running the selected release" >&2
    exit 1
}
curl --noproxy '*' --fail --silent --show-error --max-time 3 "http://127.0.0.1:$port/api/health" |
    "$release/.venv/bin/python" -I -B -c 'import json,sys; sys.exit(json.load(sys.stdin).get("status") != "healthy")'
echo "Healthy: $revision"
