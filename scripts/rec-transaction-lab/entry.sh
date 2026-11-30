#!/bin/sh
# usage: entry.sh <commit> [scenario...]  (lab container: image tar on /in/image.tar, source on /work)
set -eu
export DSIG_LAB=private-daemon
mkdir -p /run/clamav
/usr/bin/dockerd --host=unix:///var/run/docker.sock >/tmp/dockerd.log 2>&1 &
for i in $(seq 1 60); do /usr/bin/docker info >/dev/null 2>&1 && break; sleep 1; done
/usr/bin/docker info >/dev/null 2>&1 || { tail -20 /tmp/dockerd.log >&2; exit 1; }
/usr/bin/docker load -q -i /in/image.tar >&2
cd /work
exec python -B scripts/rec_transaction_lab.py "$@"
