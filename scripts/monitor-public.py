"""Read-only probes for the public DSIG site; no credentials or redirects."""
import argparse
import http.client
import re
import json
import ssl
import time
from datetime import datetime, timezone

HOST = 'dsig-consulting.com'


def probe(path):
    connection = http.client.HTTPSConnection(HOST, timeout=8, context=ssl.create_default_context())
    start = time.monotonic()
    try:
        connection.connect()
        expires = ssl.cert_time_to_seconds(connection.sock.getpeercert()['notAfter'])
        connection.request('GET', path)
        response = connection.getresponse()
        return response.status, response.read(256 * 1024).decode('utf-8', errors='replace'), expires, round((time.monotonic()-start)*1000), response.getheader('X-Robots-Tag', '')
    finally:
        connection.close()


def monitor(check=probe, now=None, *, without_blog=False):
    now = time.time() if now is None else now
    checks = {}
    for path, marker in [('/healthz', 'ok'), ('/', 'rel="canonical" href="https://dsig-consulting.com/"'), ('/robots.txt', 'Sitemap: https://dsig-consulting.com/sitemap.xml'), ('/sitemap.xml', 'https://dsig-consulting.com/en.html')]:
        try:
            status, body, expires, elapsed, robots = check(path)
            days = round((expires-now)/86400, 2)
            valid = status == 200 and marker in body and days >= 21 and elapsed <= 5000
            if path == '/':
                valid = valid and 'noindex' not in robots.lower() and 'content="index,follow,max-image-preview:large"' in body
            checks[path] = {'status':'PASS' if valid else 'FAIL', 'http':status, 'ms':elapsed, 'tls_days':days}
        except (OSError, ValueError, KeyError, http.client.HTTPException):
            checks[path] = {'status':'FAIL', 'reason':'connection_or_response_error'}
    if without_blog:
        # Opt-in until the no-blog public candidate has been activated.
        for path in ('/', '/en.html', '/sitemap.xml', '/blog.html', '/blog-en.html'):
            try:
                status, body, expires, elapsed, robots = check(path)
                days = round((expires-now)/86400, 2)
                retired = path in ('/blog.html', '/blog-en.html')
                if retired:
                    # Permanent redirect; its target is checked by public-postdeploy-smoke.mjs.
                    valid = status == 301
                elif path == '/sitemap.xml':
                    valid = status == 200 and 'https://dsig-consulting.com/en.html' in body and not re.search(r'https://dsig-consulting[.]com/blog(?:[-./<]|$)', body)
                else:
                    valid = status == 200 and not re.search(r'href=["\x27](?:https://dsig-consulting[.]com)?/?blog(?:-[a-z0-9-]+)?[.]html(?:["\x27?#])', body, re.I)
                valid = valid and days >= 21 and elapsed <= 5000
                checks['without_blog:'+path] = {'status':'PASS' if valid else 'FAIL', 'http':status, 'ms':elapsed, 'tls_days':days}
            except (OSError, ValueError, KeyError, http.client.HTTPException):
                checks['without_blog:'+path] = {'status':'FAIL', 'reason':'connection_or_response_error'}
    return {'timestamp_utc':datetime.fromtimestamp(now, timezone.utc).isoformat(), 'status':'PASS' if all(c['status']=='PASS' for c in checks.values()) else 'FAIL', 'checks':checks}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--without-blog', action='store_true', help='Require retired blog routes after publication')
    result = monitor(without_blog=parser.parse_args().without_blog)
    print(json.dumps(result))
    raise SystemExit(0 if result['status']=='PASS' else 1)
