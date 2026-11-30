#!/bin/sh
# usage: entry.sh <commit> [scenario...]  (lab container: image tar on /in/image.tar, source on /work)
set -eu
export DSIG_LAB=private-daemon
mkdir -p /run/clamav
# cgroup v2: controllers can only be delegated once the root of the namespace holds no process.
if [ -f /sys/fs/cgroup/cgroup.controllers ]; then
  mkdir -p /sys/fs/cgroup/init
  for pid in $(cat /sys/fs/cgroup/cgroup.procs); do echo "$pid" > /sys/fs/cgroup/init/cgroup.procs || true; done
  sed -e 's/ / +/g' -e 's/^/+/' < /sys/fs/cgroup/cgroup.controllers > /sys/fs/cgroup/cgroup.subtree_control
fi
/usr/bin/dockerd --host=unix:///var/run/docker.sock >/tmp/dockerd.log 2>&1 &
for i in $(seq 1 60); do /usr/bin/docker info >/dev/null 2>&1 && break; sleep 1; done
/usr/bin/docker info >/dev/null 2>&1 || { tail -20 /tmp/dockerd.log >&2; exit 1; }
/usr/bin/docker load -q -i /in/image.tar >&2
cd /work
exec python -B scripts/rec_transaction_lab.py "$@"
