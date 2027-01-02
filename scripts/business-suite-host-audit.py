"""Opt-in local host diagnostics; aggregate output only, no host mutation or remote access."""
import argparse
import json
import os
import shutil
import stat
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def memory_summary(text):
    counters = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0] in ('MemTotal:', 'MemAvailable:', 'SwapTotal:', 'SwapFree:'):
            if parts[2] != 'kB' or not parts[1].isdigit():
                raise ValueError('bad_memory_counter')
            counters[parts[0]] = int(parts[1])
    if len(counters) != 4:
        raise ValueError('memory_unavailable')
    total, avail, swap, free = (counters[k] for k in ('MemTotal:', 'MemAvailable:', 'SwapTotal:', 'SwapFree:'))
    if total < 1 or avail > total or free > swap:
        raise ValueError('bad_memory_counter')
    return {'available_mib': avail // 1024, 'total_mib': total // 1024,
            'swap_used_mib': (swap - free) // 1024, 'swap_total_mib': swap // 1024}


def disk_summary(value):
    if not 0 <= value.used <= value.total or not 0 <= value.free <= value.total or value.total <= 0:
        raise ValueError('bad_disk_counter')
    return {'total_gib': value.total // 2**30, 'free_gib': value.free // 2**30,
            'used_percent': round(100 * value.used / value.total, 1)}


def container_summary(raw):
    states = ('created', 'restarting', 'running', 'removing', 'paused', 'exited', 'dead')
    counts = dict.fromkeys(states, 0)
    unhealthy = 0
    for row in raw.splitlines():
        fields = row.split('|')
        if len(fields) != 2 or fields[0] not in counts:
            raise ValueError('bad_container_state')
        counts[fields[0]] += 1
        unhealthy += fields[0] == 'running' and fields[1].endswith('(unhealthy)')
    return {'total': sum(counts.values()), 'running': counts['running'],
            'not_running': sum(counts.values()) - counts['running'], 'unhealthy': unhealthy}


def local_command(args):
    # Fixed local endpoint, no inherited Docker/SSH context, no stderr or raw output exported.
    result = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=8, check=True,
                            env={'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C'})
    if len(result.stdout) > 1024 * 1024:
        raise ValueError('diagnostic_response_too_large')
    return result.stdout.decode('utf-8')


def docker_summary():
    socket = Path('/var/run/docker.sock')
    if not stat.S_ISSOCK(socket.stat().st_mode):
        raise ValueError('local_docker_unavailable')
    return container_summary(local_command([
        '/usr/bin/docker', '--host=unix:///var/run/docker.sock', 'ps', '--all',
        '--format', '{{.State}}|{{.Status}}',
    ]))


def observed(probe):
    try:
        return {'status': 'OBSERVED', 'metrics': probe()}
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError):
        return {'status': 'UNAVAILABLE', 'metrics': {}}


def cpu_summary():
    loads = os.getloadavg()
    count = os.cpu_count()
    if count is None or count <= 0 or any(not 0 <= x < float('inf') for x in loads):
        raise ValueError('cpu_unavailable')
    return {'logical_cpus': count, 'load_1m': round(loads[0], 2),
            'load_5m': round(loads[1], 2), 'load_15m': round(loads[2], 2)}


def collect(include_docker=False):
    return {
        'scope': 'local_host_observation', 'environment_verified': False,
        'production_authorized': False, 'deployment_executed': False,
        'generated_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'memory': observed(lambda: memory_summary(Path('/proc/meminfo').read_text(encoding='ascii'))),
        'cpu': observed(cpu_summary),
        'root_filesystem': observed(lambda: disk_summary(shutil.disk_usage('/'))),
        'containers': observed(docker_summary) if include_docker else {'status': 'NOT_REQUESTED', 'metrics': {}},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--local-docker', action='store_true',
                        help='Permit aggregate read-only query to the local Docker socket.')
    args = parser.parse_args()
    print(json.dumps(collect(args.local_docker), sort_keys=True))


if __name__ == '__main__':
    main()
