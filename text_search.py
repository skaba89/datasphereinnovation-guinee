"""One text comparison for every search: case and accents never matter.

SQLite lower() is ASCII-only: "ENERGIE" or "ÉNERGIE" would miss "Énergie".
"""
import unicodedata


def fold(value):
    text = unicodedata.normalize('NFKD', str(value or ''))
    return ' '.join(''.join(c for c in text if not unicodedata.combining(c)).casefold().split())


def register(db):
    """SQL function found(needle, value...): true when the folded needle is in one value, or empty."""
    db.create_function('found', -1, lambda needle, *values: not needle or any(needle in fold(value) for value in values), deterministic=True)
