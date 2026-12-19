"""Account time budgets using only loopback and fake connections."""

from __future__ import annotations

import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import Mock, patch

from digicell import deadline, transport
from digicell.openai_api import _CallPool

ORDER = {
    "quote_request_id": "example",
    "pack_id": "NET-01",
    "version": 1,
    "mobile_q": 600,
    "wallet_q": 300,
}


class ExchangeDeadlineTests(unittest.TestCase):
    def test_continuous_input_cannot_extend_deadline(self):
        # Every inter-byte interval is well below the inactivity timeout.
        done = threading.Event()

        class SlowService(BaseHTTPRequestHandler):
            def do_GET(self):
                payload = b'{"answer":true}' + 120 * b" "
                try:
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    for byte in payload:
                        self.wfile.write(bytes([byte]))
                        self.wfile.flush()
                        time.sleep(0.02)
                except OSError:
                    pass
                finally:
                    done.set()

            def log_message(self, *_args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), SlowService) as server:
            address = transport._endpoint(f"http://127.0.0.1:{server.server_port}")
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with (
                    patch.object(transport, "URL", address),
                    deadline.turn_budget(0.30),
                ):
                    start = time.monotonic()
                    self.assertEqual(
                        transport.call("/account", token="sample"), (0, {})
                    )
                    self.assertLess(time.monotonic() - start, 1.3)
                    self.assertTrue(done.wait(1.0))
            finally:
                server.shutdown()
                thread.join(2)

    def test_connection_that_finishes_late_cannot_send_an_activation(self):
        entered, release, closed = (
            threading.Event(),
            threading.Event(),
            threading.Event(),
        )
        conn = Mock()
        conn.close.side_effect = closed.set

        def stalled_connect():
            entered.set()
            release.wait(3)

        conn.connect.side_effect = stalled_connect
        with (
            patch.object(transport, "URL", transport._endpoint("http://127.0.0.1:1")),
            patch.object(transport.http.client, "HTTPConnection", return_value=conn),
            patch.object(transport, "_EXCHANGE_SECONDS", 0.20),
            patch.object(transport, "_slots", threading.BoundedSemaphore(1)),
        ):
            try:
                self.assertEqual(transport.call("/activate", ORDER, "sample"), (0, {}))
                self.assertTrue(entered.is_set())
                # The DNS/connection job is still responsible for its slot.
                self.assertFalse(transport._slots.acquire(blocking=False))
                self.assertEqual(transport.call("/account", token="other"), (0, {}))
            finally:
                release.set()
            self.assertTrue(closed.wait(1))
            self.assertTrue(transport._slots.acquire(timeout=1))
            transport._slots.release()
            conn.request.assert_not_called()

    def test_a_lost_post_response_is_not_retried(self):
        conn = Mock()
        release, closed = threading.Event(), threading.Event()
        conn.close.side_effect = closed.set
        conn.getresponse.side_effect = lambda: (release.wait(2), Mock())[1]
        conn.sock.shutdown.side_effect = lambda *_args: release.set()
        with (
            patch.object(
                transport, "URL", transport._endpoint("https://example.invalid")
            ),
            patch.object(transport.http.client, "HTTPSConnection", return_value=conn),
            patch.object(transport, "_EXCHANGE_SECONDS", 0.15),
        ):
            self.assertEqual(transport.call("/activate", ORDER, "sample"), (0, {}))
            self.assertTrue(release.is_set())
            self.assertTrue(closed.wait(1))
            conn.request.assert_called_once()

    def test_late_turn_keeps_time_for_the_receipt(self):
        with (
            patch.object(transport, "URL", transport._endpoint("http://127.0.0.1:1")),
            patch.object(transport.http.client, "HTTPConnection") as http,
            deadline.turn_budget(3),
        ):
            self.assertEqual(transport.call("/activate", ORDER, "sample"), (0, {}))
            http.assert_not_called()
            http.return_value.getresponse.return_value.status = 200
            http.return_value.getresponse.return_value.read.return_value = b"{}"
            self.assertEqual(transport.call("/account", token="sample"), (200, {}))

    def test_nested_limits_only_shorten_and_are_reset(self):
        with deadline.turn_budget(0), deadline.turn_budget(100):
            self.assertEqual(deadline.available(2.4), 0)
            operation = Mock()
            pool = _CallPool(1)
            self.assertEqual(pool.run(operation), (None, "slow", None))
            operation.assert_not_called()
            with patch.object(transport, "_io") as io:
                self.assertEqual(transport.call("/account", token="sample"), (0, {}))
                io.submit.assert_not_called()
        self.assertEqual(deadline.available(2.4), 2.4)


if __name__ == "__main__":
    unittest.main()
