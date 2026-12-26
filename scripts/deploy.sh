#!/usr/bin/env bash
# Run on the Linux deployment host, from the received staging directory.
set -euo pipefail
umask 077
revision=${1:?Expected a Git revision}
[[ "$revision" =~ ^[0-9a-f]{40}$ ]] || exit 2
root=${PILOTDECK_HOME:-/opt/pilotdeck}
unit=pilotdeck.service
port=${PILOTDECK_HEALTH_PORT:-8689}
[[ "$root" == /* && "$root" != / && "$port" =~ ^[0-9]{1,5}$ ]] || exit 2
(( 10#$port >= 1 && 10#$port <= 65535 )) || exit 2
case "$(uname -s)" in
    MINGW*|MSYS*) python=python ;;
    *) python=python3 ;;
esac
"$python" -I -B scripts/release_archive.py "$revision"
[[ "$(systemctl show -p WorkingDirectory --value "$unit")" == "$root/current" ]] || {
    echo "Configure $unit to use $root/current first" >&2
    exit 1
}
mkdir -p "$root"/{releases,data,backups}
exec 9>"$root/.deploy.lock"
flock -n 9 || { echo "Another deployment is active" >&2; exit 1; }
current="$root/current"
if [[ -e "$current" && ! -L "$current" ]]; then
    echo "Refusing to replace a non-symlink current directory" >&2
    exit 1
fi
previous=""
if [[ -L "$current" ]]; then
    previous=$(readlink -f "$current")
    [[ "$previous" == "$root/releases/"* ]] || { echo "Unmanaged current release" >&2; exit 1; }
fi
release=$(mktemp -d "$root/releases/$revision.XXXXXXXX")
python3 -I -B scripts/release_archive.py "$revision" --extract "$release"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else "Python 3.10+ required")'
python3 -m venv "$release/.venv"
python="$release/.venv/bin/python"
"$python" -m pip install --disable-pip-version-check -r "$release/requirements.txt"
"$python" -m pip check

database="$root/data/pm.db"
snapshot=()
if [[ -f "$database" ]]; then
    backup="$root/backups/$(date -u +%Y%m%dT%H%M%SZ)-$(basename "$release").db"
    "$python" "$release/scripts/sqlite_backup.py" --db "$database" --out "$backup" \
        --no-checkpoint --no-truncate-wal
    snapshot=("$backup")
    echo "Pre-deploy backup: $backup"
elif [[ -L "$current" ]]; then
    echo "Existing release has no shared database. Check data paths before deploying." >&2
    exit 1
fi
"$python" -I -B scripts/check_release.py "$release" "${snapshot[@]}"
ln -s "$root/data" "$release/data"

# The temporary link and current live on the same filesystem.
echo "Previous release: ${previous:-none}"
ln -s "$release" "$release.activate"
mv -Tf "$release.activate" "$current"
if sudo -n systemctl restart "$unit"; then
    for attempt in {1..20}; do
        if bash scripts/health.sh "$revision"; then
            exit 0
        fi
        sleep 2
    done
fi
# An older binary may not understand a migrated database.
echo "Deployment failed after activation. Check journal and schema before rollback. Previous: ${previous:-none}" >&2
exit 1
