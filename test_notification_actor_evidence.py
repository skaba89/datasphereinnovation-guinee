"""Notification acknowledgements remain isolated per authenticated actor."""
import json
import unittest
import uuid
from test_business_routes import BusinessServer

class NotificationActorEvidenceTests(unittest.TestCase):
    def test_read_is_private_and_idempotent(self):
        s = BusinessServer(self)
        first = s.session("ADMIN")
        second = s.session("DIRECTION")
        forbidden, other_domain = s.session("CONTROLE"), s.session("COMMERCIAL")
        ident = str(uuid.uuid4())
        with s.db() as db, db:
            db.execute("INSERT INTO notifications(id,kind,entity_id,due,priority,label,details) VALUES(?,?,?,?,?,?,?)",
                       (ident, "QA", "entity", "2099-01-01", "A_TRAITER", "Fictif", "Fictif"))
        path = "/api/admin/notifications"
        def unread(token):
            code, raw = s.call("GET", path + "?state=unread", session=token)
            self.assertEqual(code, 200)
            return json.loads(raw)["unread"]
        self.assertEqual((unread(first), unread(second)), (1, 1))
        self.assertEqual(s.call("POST", path, {"id": ident}, session=forbidden)[0], 403)
        self.assertEqual(s.call("POST", path, {"id": ident}, session=other_domain)[0], 404)
        for _ in range(2):
            self.assertEqual(s.call("POST", path, {"id": ident}, session=first)[0], 200)
        self.assertEqual((unread(first), unread(second)), (0, 1))
        with s.db() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM notification_reads WHERE notification_id=?", (ident,)).fetchone()[0], 1)
