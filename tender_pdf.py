"""Text of a tender PDF, read in a separate process (V341).

A PDF from outside is untrusted: the reader runs without the server's secrets, with bounded memory, time and
output, and one file at a time. Nothing is written to disk. There is no OCR: a scanned page has no text, and
its number is returned so that a person reads it.
"""
import json
import os
import re
import subprocess
import sys
import threading

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGES, MAX_TEXT = 300, 400_000
MEMORY, SECONDS = 384 * 1024 * 1024, 20
SLOT = threading.BoundedSemaphore(1)
BULLET = re.compile(r"\s*(?:[-–—•*▪◦]|\(?[0-9]{1,2}[.)]|\(?[a-z][.)])\s+")


class Refused(Exception):
    """An explanation for the person importing the file."""


def reflow(page):
    """Join the lines a PDF cuts in the middle of a sentence."""
    lines = []
    for line in (x.strip() for x in page.splitlines()):
        if line and lines and lines[-1] and not lines[-1].endswith(('.', ';', ':', '!', '?')) and not BULLET.match(line) and line[0].islower():
            lines[-1] += ' ' + line
        else:
            lines.append(line)
    return '\n'.join(lines)


def pages(data):
    """(text of each page, True when the document is longer than what was read)."""
    if not SLOT.acquire(timeout=5):
        raise Refused('Un autre document est en cours de lecture. Réessayez dans un instant.')
    try:
        # No inherited environment: the keys of the server stay out of the reader.
        env = {k: os.environ[k] for k in ('PATH', 'PYTHONPATH') if k in os.environ} | {'PYTHONDONTWRITEBYTECODE': '1'}
        done = subprocess.run([sys.executable, os.path.abspath(__file__)], input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, timeout=SECONDS + 10)
    except subprocess.TimeoutExpired:
        raise Refused('Document trop long à lire. Collez plutôt son texte.') from None
    finally:
        SLOT.release()
    if done.returncode == 3:
        raise Refused('Ce PDF est protégé par un mot de passe.')
    if done.returncode:
        raise Refused('PDF illisible. Collez plutôt son texte.')
    result = json.loads(done.stdout)
    texts = [reflow(x) for x in result['pages']]
    if not any(x.strip() for x in texts):
        raise Refused('Ce PDF ne contient pas de texte : il est sans doute numérisé. Collez son texte ; aucune reconnaissance de caractères n’est disponible.')
    return texts, result['truncated']


def main():
    import io
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    resource.setrlimit(resource.RLIMIT_CPU, (SECONDS, SECONDS))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    import pypdf
    reader = pypdf.PdfReader(io.BytesIO(sys.stdin.buffer.read(MAX_BYTES + 1)))
    if reader.is_encrypted and not reader.decrypt(''):
        return 3
    found, size, truncated = [], 0, len(reader.pages) > MAX_PAGES
    for page in reader.pages[:MAX_PAGES]:
        text = page.extract_text() or ''
        if size + len(text) > MAX_TEXT:
            truncated = True
            break
        size += len(text)
        found.append(text)
    sys.stdout.write(json.dumps({'pages': found, 'truncated': truncated}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
