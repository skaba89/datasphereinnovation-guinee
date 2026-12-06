import errno
import io
import json
import unittest
from contextlib import redirect_stderr

import server


class HTTPDisconnectObservabilityTests(unittest.TestCase):
    def test_boundary_classification_without_peer_or_exception_details(self):
        http = object.__new__(server.BoundedHTTPServer)
        cases = (
            (BrokenPipeError(errno.EPIPE, "private marker"), "client_disconnect"),
            (ConnectionResetError(errno.ECONNRESET, "private marker"), "client_disconnect"),
            (OSError(errno.EIO, "private marker"), "error"),
            (RuntimeError("private marker"), "error"),
        )
        for error, expected in cases:
            with self.subTest(error=type(error).__name__):
                output = io.StringIO()
                with redirect_stderr(output):
                    try:
                        raise error
                    except Exception:
                        http.handle_error(None, ("private peer", 1234))
                record = json.loads(output.getvalue())
                self.assertEqual(record["event"], expected)
                self.assertEqual(record["error"], type(error).__name__)
                self.assertEqual(set(record), {"event", "error", "time"})
                self.assertNotIn("private", output.getvalue())


if __name__ == "__main__":
    unittest.main()
