"""REC recovery rehearsal on a dedicated, empty local Docker host."""
import argparse
import base64
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import tempfile
import time
import uuid


def docker(*args, **kwargs):
    return subprocess.run(["docker", "--host", "unix:///var/run/docker.sock", *args],
                          check=True, timeout=180, **kwargs)


def private_input(path, expected):
    path = Path(path)
    if not re.fullmatch("[a-f0-9]{64}", expected):
        raise ValueError("invalid trusted digest")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("input must be a private regular file owned by caller")
        h = hashlib.sha256()
        for block in iter(lambda: source.read(1024**2), b""):
            h.update(block)
        if h.hexdigest() != expected:
            raise ValueError("input digest mismatch")


def require_empty_host():
    # Refuse stopped containers and existing volumes as well as live services.
    for args in [("ps", "-aq"), ("volume", "ls", "-q")]:
        if docker(*args, stdout=subprocess.PIPE).stdout.strip():
            raise ValueError("dedicated empty Docker host required")
    nets = docker("network", "ls", "--format", "{{.Name}}", stdout=subprocess.PIPE)
    if set(nets.stdout.decode().splitlines()) - {"bridge", "host", "none"}:
        raise ValueError("custom Docker networks present")


def isolation_args(name, image, worker=None):
    if not re.fullmatch(r"dsig-pra-[0-9a-f]{32}", name):
        raise ValueError("invalid rehearsal name")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        raise ValueError("immutable image ID required")
    return ["run", "--rm", "-i", "--name", name, "--pull", "never",
            "--network", "none", "--read-only",
            "--tmpfs", "/tmp:rw,nosuid,nodev,size=512m,mode=1777",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--user", "10001:10001", "--memory", "768m", "--pids-limit", "128",
            "--log-driver", "none", "--entrypoint", "python", image, "-c", worker or WORKER]


# Only the backup key is necessary for a structural restore. Fresh admin token
# prevents access using the original administrative credential. Also run from a
# source tree by run_native: no fixed path, no fixed port.
WORKER = r"""
import base64, collections, json, os, pathlib, secrets, socket, subprocess, sys, tempfile, time
import urllib.request
from contextlib import closing
import operations

def quote(name):
    return '"' + name.replace('"', '""') + '"'

def rows(path, shape=None):
    with closing(operations.readonly(path)) as conn:
        conn.text_factory = bytes
        if shape is None:
            names = [r[0].decode() for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
                     if not r[0].startswith(b"sqlite_")]
            shape = {n: [r[0].decode() for r in conn.execute("SELECT name FROM pragma_table_info(?)", (n,))]
                     for n in names}
        found = {}
        for name, columns in shape.items():
            # typeof distinguishes TEXT from BLOB, both read as bytes here. Table-qualified, so
            # that a column dropped by a migration is an error, not a string literal.
            fields = ",".join(f"t.{quote(c)},typeof(t.{quote(c)})" for c in columns)
            found[name] = collections.Counter(repr(r) for r in conn.execute(f"SELECT {fields} FROM {quote(name)} AS t"))
        return shape, found

key = sys.stdin.buffer.readline(256).strip().decode("ascii")
work = pathlib.Path(tempfile.mkdtemp(prefix="dsig-pra-"))
served = pathlib.Path.cwd() / "dist"
os.environ.update(DSIG_ENV="REC", DSIG_DB=str(work / "restored.sqlite3"),
                  DSIG_BACKUP_KEY=key, DSIG_ADMIN_TOKEN=secrets.token_urlsafe(48),
                  DSIG_HTTPS_ORIGIN="https://recovery.invalid", DSIG_CLAMD_SOCKET="")
backup = work / "backup.dsigbak"
data = sys.stdin.buffer.read(operations.MAX_ENCRYPTED_BYTES + 1)
if not data or len(data) > operations.MAX_ENCRYPTED_BYTES:
    raise ValueError("invalid backup size")
operations.write_new(backup, data)
db = pathlib.Path(os.environ["DSIG_DB"])
operations.restore_isolated(backup, db, work / "never-active.sqlite3", served)
backup.unlink()

def check():
    operations.verify(db)
    with closing(operations.readonly(db)) as conn:
        if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("foreign key violations")
        if conn.execute("SELECT count(*) FROM sessions").fetchone() != (0,):
            raise ValueError("old sessions retained")
        return conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]

count = check()
shape, before = rows(db)
with socket.socket() as probe:
    probe.bind(("127.0.0.1", 0))
    port = str(probe.getsockname()[1])
app = subprocess.Popen([sys.executable, "server.py", "--port", port], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL,
                       env={k: v for k, v in os.environ.items() if k != "DSIG_BACKUP_KEY"})
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
try:
    for attempt in range(60):
        if app.poll() is not None:
            raise ValueError("application exited")
        try:
            for endpoint, expected in (("health", "ok"), ("ready", "ready")):
                with opener.open("http://127.0.0.1:" + port + "/api/" + endpoint, timeout=2) as res:
                    if json.load(res)["status"] != expected:
                        raise ValueError("unexpected health status")
            break
        except OSError:
            time.sleep(0.5)
    else:
        raise ValueError("application unavailable")
    if app.poll() is not None:
        raise ValueError("application exited")
finally:
    app.terminate()
    try:
        app.wait(timeout=5)
    except subprocess.TimeoutExpired:
        app.kill()
        app.wait()
check()
_, after = rows(db, shape)
if any(before[name] - after[name] for name in before):
    raise ValueError("rows lost or changed by application start")
migrated = work / "migrated.dsigbak"
operations.encrypted_backup(db, migrated, served)
print(json.dumps({"sqlite_integrity": "PASS", "foreign_keys": "PASS",
                  "sessions_invalidated": True, "tables": count, "rows_preserved": True,
                  "rows": sum(sum(c.values()) for c in before.values()),
                  "health": "PASS", "ready": "PASS"}))
print(base64.b64encode(migrated.read_bytes()).decode("ascii"))
"""


def parse_worker(output):
    lines = output.split(b"\n")
    if len(lines) != 3 or lines[2]:
        raise ValueError("unexpected worker output")
    return json.loads(lines[0]), base64.b64decode(lines[1], validate=True)


def run_native(app_root, key, payload, temporary):
    """Start the release found in app_root on a disposable copy; the whole process group dies with us."""
    with tempfile.TemporaryDirectory(prefix="dsig-pra-native-", dir=temporary) as work:
        env = dict(PATH=os.defpath, HOME=work, TMPDIR=work, PYTHONDONTWRITEBYTECODE="1")
        child = subprocess.Popen([sys.executable, "-B", "-c", WORKER], cwd=app_root, env=env,
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            output, _ = child.communicate(key.encode() + b"\n" + payload, timeout=180)
            if child.returncode != 0:
                raise ValueError("release rejected the restored database")
            return parse_worker(output)
        finally:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait()
            for stream in (child.stdin, child.stdout):
                try:
                    stream.close()
                except BrokenPipeError:
                    pass


def run_image(image, key, payload, *, worker=None):
    """Same rehearsal inside an immutable local image: no network, mount, volume or published port."""
    name = "dsig-pra-" + uuid.uuid4().hex
    command = isolation_args(name, image, worker)
    actual = docker("image", "inspect", "--format", "{{.Id}}", image,
                    stdout=subprocess.PIPE).stdout.decode().strip()
    if actual != image:
        raise ValueError("image ID mismatch")
    try:
        return parse_worker(docker(*command, input=key.encode() + b"\n" + payload,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout)
    finally:
        # --rm removes an exited container. On timeout, remove only the uniquely
        # named rehearsal container, never prune images or volumes.
        try:
            docker("rm", "-f", name, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image-tar", required=True, type=Path)
    parser.add_argument("--image-sha256", required=True)
    parser.add_argument("--image-id", required=True)
    parser.add_argument("--backup", required=True, type=Path)
    parser.add_argument("--backup-sha256", required=True)
    parser.add_argument("--dedicated-recovery-host", action="store_true", required=True)
    args = parser.parse_args()
    start = time.monotonic()
    try:
        isolation_args("dsig-pra-" + uuid.uuid4().hex, args.image_id)
        require_empty_host()
        private_input(args.image_tar, args.image_sha256)
        private_input(args.backup, args.backup_sha256)
        # A trusted, separately verified Docker save archive is mandatory.
        docker("load", "--input", str(args.image_tar), stdout=subprocess.DEVNULL)
        actual = docker("image", "inspect", "--format", "{{.Id}}", args.image_id,
                        stdout=subprocess.PIPE).stdout.decode().strip()
        if actual != args.image_id:
            raise ValueError("image ID mismatch")
        require_empty_host()
        key = getpass.getpass("Backup Fernet key (not logged): ")
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}=", key):
            raise ValueError("invalid key format")
        # Temporary anonymous file contains encrypted backup and key only.
        # Use memory rather than a named file on disk.
        with open(args.backup, "rb") as source:
            payload = source.read(128 * 1024**2 + 1)
        if len(payload) > 128 * 1024**2 or hashlib.sha256(payload).hexdigest() != args.backup_sha256:
            raise ValueError("backup size or digest mismatch")
        report, _ = run_image(args.image_id, key, payload)
        if any(report.get(k) != "PASS" for k in ("sqlite_integrity", "foreign_keys", "health", "ready")):
            raise ValueError("incomplete restore report")
        report.update(image_id=args.image_id, elapsed_seconds=round(time.monotonic()-start, 2),
                      production_authorized=False, full_disaster_recovery_test=False)
        print(json.dumps(report))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print("FAIL: recovery rehearsal (" + type(exc).__name__ + ")")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
