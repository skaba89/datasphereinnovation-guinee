#!/usr/bin/env bash
set -euo pipefail
umask 077
container=dsig-rec-dsig-1
# Pin the source by engine ID and startup generation, never by mutable name.
source_identity() {
  docker container inspect --format '{{.Id}} {{.Image}} {{.State.StartedAt}} {{.State.Status}} {{index .Config.Labels "com.docker.compose.project"}} {{index .Config.Labels "com.docker.compose.service"}}' "$1"
}
identity=$(source_identity "$container")
read -r cid image started state project service <<< "$identity"
[[ "$cid" =~ ^[0-9a-f]{64}$ && "$image" =~ ^sha256:[0-9a-f]{64}$ ]]
[[ -n "$started" && "$state" == running && "$project" == dsig-rec && "$service" == dsig ]]
assert_source() {
  [[ "$(source_identity "$container")" == "$identity" && "$(source_identity "$cid")" == "$identity" ]]
}
assert_source
docker exec "$cid" python -c 'import os; assert os.environ.get("DSIG_ENV") == "REC"'
directory="${DSIG_BACKUP_DIR:-$HOME/dsig-backups}"
mkdir -p -m 700 -- "$directory"
[[ -d "$directory" && ! -L "$directory" && -O "$directory" ]]
[[ "$(stat -c %a "$directory")" == 700 ]]
exec 9>"$directory/.backup.lock"
flock -n 9 || { echo 'Backup already running' >&2; exit 1; }
stamp=$(date -u +%Y%m%dT%H%M%SZ)
destination="$directory/dsig-rec-$stamp.dsigbak"
stage=''
remote=''
cleanup() {
  if [[ "$remote" =~ ^/tmp/dsig-backup\.[a-zA-Z0-9]+$ ]]; then
    docker exec "$cid" rm -f -- "$remote/archive.dsigbak" "$remote/restored.sqlite3" || true
    docker exec "$cid" rmdir -- "$remote" || true
  fi
  if [[ -n "$stage" ]]; then rm -f -- "$stage"; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
# The lock is held: a partial file left by a killed run belongs to nobody.
find "$directory" -maxdepth 1 -type f -name '.partial.????????' -delete
[[ ! -e "$destination" && ! -L "$destination" ]]
docker exec "$cid" python preflight.py
remote=$(docker exec "$cid" mktemp -d /tmp/dsig-backup.XXXXXXXX)
[[ "$remote" =~ ^/tmp/dsig-backup\.[a-zA-Z0-9]+$ ]]
stage=$(mktemp "$directory/.partial.XXXXXXXX")
docker exec "$cid" python server.py --backup-encrypted "$remote/archive.dsigbak"
# Probe the pinned image's CLI; a failed probe is not an old-version signal.
help=$(docker exec "$cid" python server.py --help)
assert_source
if grep -Fq -- '--verify-encrypted-backup' <<< "$help"; then
  # Never fall back if the new verification itself fails.
  docker exec "$cid" python server.py --verify-encrypted-backup "$remote/archive.dsigbak"
elif grep -Fq -- '--restore-isolated' <<< "$help"; then
  docker exec "$cid" python server.py --restore-isolated "$remote/archive.dsigbak" "$remote/restored.sqlite3"
else
  echo 'Unsupported backup verification CLI' >&2
  exit 1
fi
docker exec "$cid" cat "$remote/archive.dsigbak" > "$stage"
[[ -s "$stage" ]]
expected=$(docker exec "$cid" sha256sum "$remote/archive.dsigbak")
actual=$(sha256sum "$stage")
[[ "${expected%% *}" =~ ^[0-9a-f]{64}$ && "${expected%% *}" == "${actual%% *}" ]]
assert_source
# Remove the plaintext restore and encrypted temporary copy before publishing.
docker exec "$cid" rm -f -- "$remote/archive.dsigbak" "$remote/restored.sqlite3"
docker exec "$cid" rmdir -- "$remote"
remote=''
assert_source
sync -- "$stage"
ln -T -- "$stage" "$destination"
rm -f -- "$stage"
stage=''
sync -- "$directory"
echo "Verified backup: $destination"
sha256sum "$destination"
