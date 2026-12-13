"""Credit notes on mission receivables (V304): internal register, no statutory document.

A credit note reduces what a client still owes on one receivable. It never changes the receivable or
its payments, cannot be edited or deleted, and cannot exceed the open balance: refunding money already
received is a separate operation that this register does not handle.
The balance rule lives here only: receivable - payments (corrected, see payment_corrections) - credit notes.
"""
from datetime import date
from decimal import Decimal


def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS credit_notes(
        id TEXT PRIMARY KEY, invoice_id TEXT NOT NULL REFERENCES invoices(id),
        reference TEXT NOT NULL UNIQUE COLLATE NOCASE, amount TEXT NOT NULL, issued_date TEXT NOT NULL,
        reason TEXT NOT NULL, actor TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
    db.execute('CREATE INDEX IF NOT EXISTS credit_notes_invoice ON credit_notes(invoice_id)')


def credited(db, invoice_id):
    return sum((Decimal(r[0]) for r in db.execute('SELECT amount FROM credit_notes WHERE invoice_id=?', (invoice_id,))), Decimal(0))


def mission_credited(db, mission_id):
    return sum((Decimal(r[0]) for r in db.execute('''SELECT c.amount FROM credit_notes c JOIN invoices i ON i.id=c.invoice_id
        WHERE i.mission_id=?''', (mission_id,))), Decimal(0))


def paid(db, invoice_id):
    return sum((Decimal(r[0]) for r in db.execute('SELECT amount FROM payment_movements WHERE invoice_id=?', (invoice_id,))), Decimal(0))


def balance(db, invoice_id, amount):
    return Decimal(amount) - paid(db, invoice_id) - credited(db, invoice_id)


def listed(db, invoice_id):
    return [dict(zip(('reference', 'amount', 'issued_on', 'reason'), tuple(r))) for r in db.execute(
        'SELECT reference,amount,issued_date,reason FROM credit_notes WHERE invoice_id=? ORDER BY issued_date,id', (invoice_id,))]


def valid(values):
    if set(values) != {'invoice_id', 'reference', 'amount', 'issued_date', 'reason'} or not values['reference'] or not values['reason']:
        raise ValueError()
    if date.fromisoformat(values['issued_date']).isoformat() != values['issued_date'] or values['issued_date'] > date.today().isoformat():
        raise ValueError()


def record(db, ident, values, amount, actor):
    """Store one credit note inside the caller's write transaction. Returns False above the open balance."""
    invoice = db.execute('SELECT amount FROM invoices WHERE id=?', (values['invoice_id'],)).fetchone()
    if amount > balance(db, values['invoice_id'], invoice[0]):
        return False
    db.execute('INSERT INTO credit_notes(id,invoice_id,reference,amount,issued_date,reason,actor) VALUES(?,?,?,?,?,?,?)',
               (ident, values['invoice_id'], values['reference'], str(amount), values['issued_date'], values['reason'], actor))
    return True
