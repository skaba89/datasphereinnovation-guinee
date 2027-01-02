"""Review-only Caddy fixture and opt-in DNS/TLS observation; never change DNS or Caddy."""
import argparse
import ipaddress
import json
from pathlib import Path
import socket
import ssl
import sys

# Already declared as proposed origin in prod_config.py / compose.prod.yaml.
HOST = 'app.dsig-consulting.com'
CANDIDATE = Path(__file__).resolve().parent / 'deploy/prod-review/Caddyfile.offline'
MAX_INPUT = 8192
MAX_ADDRESSES = 8
EXPECTED = b'''{
	admin off
	auto_https off
	persist_config off
}

# Standalone offline rehearsal only; never import into a shared proxy.
# The second address refuses every other Host: without it Caddy answers 200 with an empty body.
http://business-suite.invalid:18089, http://:18089 {
	bind 127.0.0.1
	header {
		-Server
		Cache-Control no-store
		X-Content-Type-Options nosniff
		X-Frame-Options DENY
	}
	respond "Production locked" 503
}
'''


def verify_candidate(raw):
    """Exact generated deny-only fixture, not a Caddy parser or runtime claim."""
    return isinstance(raw, bytes) and raw == EXPECTED


def approved_ips(values):
    if not isinstance(values, list) or not 1 <= len(values) <= MAX_ADDRESSES:
        raise ValueError('invalid address list')
    addresses = set()
    for value in values:
        if not isinstance(value, str) or '%' in value:
            raise ValueError('invalid address')
        ip = ipaddress.ip_address(value)
        if (not ip.is_global or ip.is_multicast or ip.is_loopback or ip.is_link_local
                or ip.is_reserved or ip.is_unspecified
                or isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None):
            raise ValueError('nonpublic address')
        if ip in addresses:
            raise ValueError('duplicate address')
        addresses.add(ip)
    return addresses


def resolve():
    # Local resolver snapshot, not an authoritative zone/DNSSEC proof.
    return sorted({entry[4][0] for entry in
                   socket.getaddrinfo(HOST, 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)})


def tls_observe(ip):
    # Connect to the explicitly approved address, never a new DNS answer.
    # Default trust store + exact SNI verification. No HTTP request or credential.
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    with socket.create_connection((str(ip), 443), timeout=5) as raw:
        with context.wrap_socket(raw, server_hostname=HOST) as connection:
            return connection.version() in ('TLSv1.2', 'TLSv1.3')


def inspect(candidate, expected=None, *, observe=False, resolver=resolve, tls=tls_observe):
    checks = {'deny_only_fixture': 'PASS' if verify_candidate(candidate) else 'FAIL',
              'expected_addresses': 'NOT_RUN', 'dns_snapshot': 'NOT_RUN', 'tls_snapshot': 'NOT_RUN'}
    if checks['deny_only_fixture'] == 'PASS' and observe is True:
        try:
            checks['expected_addresses'] = 'FAIL'
            pinned = approved_ips(expected)
            checks['expected_addresses'] = 'PASS'
            checks['dns_snapshot'] = 'FAIL'
            if approved_ips(resolver()) != pinned:
                raise ValueError('unapproved DNS answer')
            checks['dns_snapshot'] = 'PASS'
            checks['tls_snapshot'] = 'FAIL'
            if all(tls(ip) is True for ip in sorted(pinned, key=lambda a: (a.version, int(a)))):
                checks['tls_snapshot'] = 'PASS'
        except (OSError, ValueError, TypeError, UnicodeError):
            pass
    wanted = ('deny_only_fixture',) if not observe else tuple(checks)
    return {'status': 'PASS' if all(checks[k] == 'PASS' for k in wanted) else 'FAIL',
            'scope': 'explicit_dns_tls_snapshot' if observe else 'offline_fixture_only',
            'checks': checks, 'caddy_adapted': False, 'caddy_runtime_validated': False,
            'dns_changed': False, 'tls_issued': False, 'proxy_reloaded': False,
            'production_authorized': False}


def unique_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('duplicate field')
        out[key] = value
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--observe', action='store_true',
                        help='explicitly perform DNS lookup and TLS handshake only')
    args = parser.parse_args()
    candidate, expected = b'', None
    try:
        with CANDIDATE.open('rb') as stream:
            candidate = stream.read(MAX_INPUT + 1)
        if args.observe:
            raw = sys.stdin.buffer.read(MAX_INPUT + 1)
            if not 0 < len(raw) <= MAX_INPUT:
                raise ValueError('invalid input size')
            request = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object)
            if not isinstance(request, dict) or set(request) != {'expected_public_addresses'}:
                raise ValueError('invalid request')
            expected = request['expected_public_addresses']
    except (OSError, ValueError, RecursionError):
        candidate = b''
    report = inspect(candidate, expected, observe=args.observe)
    print(json.dumps(report, sort_keys=True))
    return int(report['status'] != 'PASS')


if __name__ == '__main__':
    raise SystemExit(main())
