#!/usr/bin/env bash
# Send this build only. SSH host trust and credentials belong to the Jenkins node.
set -euo pipefail
cd "$(dirname "$0")/.."
case "$#:${1:-}" in
    0:) : "${GIT_COMMIT:?Missing checkout revision}" ;;
    1:--check) GIT_COMMIT=${GIT_COMMIT:-$(git rev-parse HEAD)} ;;
    *) echo "Usage: bash scripts/publish.sh [--check]" >&2; exit 2 ;;
esac
[[ "$GIT_COMMIT" =~ ^[0-9a-f]{40}$ && "$GIT_COMMIT" == "$(git rev-parse HEAD)" ]] || {
    echo "Checkout does not match the requested release" >&2
    exit 1
}
case "$(uname -s)" in
    MINGW*|MSYS*) python=python ;;
    *) python=python3 ;;
esac
"$python" -I -B scripts/release_archive.py "$GIT_COMMIT"
changes=$(git status --porcelain -- scripts)
if [[ -n "$changes" ]]; then
    echo "Deployment scripts differ from the checkout" >&2
    exit 1
fi
if [[ "${1:-}" == --check ]]; then
    echo "Publish preflight passed. No SSH connection made."
    exit 0
fi
: "${PILOTDECK_SSH_HOST:?Set a host or SSH config alias}"
: "${PILOTDECK_SSH_USER:?Set the deployment user}"
: "${PILOTDECK_SSH_KEY:?Set the SSH private key file}"
[[ "$PILOTDECK_SSH_HOST" =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ ]]
[[ "$PILOTDECK_SSH_USER" =~ ^[a-zA-Z0-9_][a-zA-Z0-9._-]*$ ]]
[[ -r "$PILOTDECK_SSH_KEY" ]]
target="$PILOTDECK_SSH_USER@$PILOTDECK_SSH_HOST"
tar -cf - scripts/deploy.sh scripts/health.sh scripts/release_archive.py scripts/check_release.py .ci/artifacts/pilotdeck.tar.gz{,.sha256} |
    ssh -T -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes \
        -o ConnectTimeout=15 -i "$PILOTDECK_SSH_KEY" "$target" "
            set -eu
            umask 077
            stage=\$(mktemp -d)
            trap 'rm -rf -- \"\$stage\"' EXIT
            cd \"\$stage\"
            tar -xf -
            bash scripts/deploy.sh $GIT_COMMIT
        "
