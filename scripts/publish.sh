#!/usr/bin/env bash
# Send this build only. SSH host trust and credentials belong to the Jenkins node.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${PILOTDECK_SSH_HOST:?Set a host or SSH config alias}"
: "${PILOTDECK_SSH_USER:?Set the deployment user}"
: "${PILOTDECK_SSH_KEY:?Set the SSH private key file}"
: "${GIT_COMMIT:?Missing checkout revision}"
[[ "$GIT_COMMIT" =~ ^[0-9a-f]{40}$ && "$GIT_COMMIT" == "$(git rev-parse HEAD)" ]]
[[ "$PILOTDECK_SSH_HOST" =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ ]]
[[ "$PILOTDECK_SSH_USER" =~ ^[a-zA-Z0-9_][a-zA-Z0-9._-]*$ ]]
[[ -r "$PILOTDECK_SSH_KEY" ]]
(cd .ci/artifacts && sha256sum -c pilotdeck.tar.gz.sha256)
[[ "$(tar -xOf .ci/artifacts/pilotdeck.tar.gz REVISION)" == "$GIT_COMMIT" ]] || {
    echo "Refusing to upload a different revision or a local build" >&2
    exit 1
}
target="$PILOTDECK_SSH_USER@$PILOTDECK_SSH_HOST"
tar -cf - scripts/deploy.sh scripts/check_release.py .ci/artifacts/pilotdeck.tar.gz{,.sha256} |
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
