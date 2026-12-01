"""The only module allowed to mutate the live REC container.

Exactly two command shapes are accepted: the fixed Compose replacement of the
dsig service, and stopping one container by its full identifier. No shell, no
inherited environment, no output retention, never a retry.
"""
import re
import subprocess

from rec_live_preflight import DOCKER
from rec_protected_service_inventory import CID
from rec_replacement_runner_fixture import COMMAND

TIMEOUTS = dict(replace=240, stop=60)
ENVIRONMENT = {'PATH': '/usr/bin:/bin', 'HOME': '/root', 'DOCKER_HOST': 'unix:///var/run/docker.sock'}


def stop_command(container_id):
    return [DOCKER, 'container', 'stop', '-t', '30', container_id]


def classify(args):
    if type(args) is not list or any(type(a) is not str for a in args):
        raise ValueError('command rejected')
    if args == list(COMMAND):
        return 'replace'
    if len(args) == 6 and re.fullmatch(CID, args[5]) and args == stop_command(args[5]):
        return 'stop'
    raise ValueError('command rejected')


def execute(args, *, run=subprocess.run):
    """Return an outcome, not a proof: callers must observe the daemon afterwards."""
    kind = classify(args)
    result = dict(kind=kind, outcome='UNKNOWN', ambiguous=True, automatic_retry=False,
                  production_authorized=False)
    try:
        done = run(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=TIMEOUTS[kind], env=dict(ENVIRONMENT),
                   cwd='/', check=False)
        if done.returncode == 0:
            result.update(outcome='COMPLETED', ambiguous=False)
        else:
            result.update(outcome='FAILED')
    except subprocess.TimeoutExpired:
        result.update(outcome='TIMEOUT')
    except OSError:
        result.update(outcome='NOT_STARTED')
    return result
