import sqlite3
import unittest
from kora_export import export_receivables, verify_export

class ExportContractTests(unittest.TestCase):
    def test_export_rejects_invalid_source(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE invoices(id,reference,mission_id,amount,due_date);
        CREATE TABLE missions(id,quote_id);
        CREATE TABLE quotes(id,currency);
        CREATE TABLE payment_movements(invoice_id,amount);
        CREATE TABLE credit_notes(invoice_id,amount);
        INSERT INTO missions VALUES ('m','q');
        INSERT INTO quotes VALUES ('q','GNF');
        INSERT INTO invoices VALUES ('00000000-0000-4000-8000-000000000001','INV','m','100.5','2026-12-10');
        """)
        with self.assertRaises(ValueError): export_receivables(db)
        db.execute("UPDATE invoices SET amount='100'")
        self.assertTrue(verify_export(export_receivables(db))["digest_valid"])
