"""Verify the organizer wire contract without making external requests."""

import json
import unittest
from unittest.mock import patch

from digicell import transport


class TransportTests(unittest.TestCase):
    def setUp(self):
        for target, attr, value in (
            (transport, "PRACTICE", True),
            (transport, "URL", transport._endpoint("http://127.0.0.1:8765/demo/")),
        ):
            stub = patch.object(target, attr, value)
            stub.start()
            self.addCleanup(stub.stop)
        client = patch.object(transport.http.client, "HTTPConnection")
        self.factory = client.start()
        self.addCleanup(client.stop)
        self.client = self.factory.return_value
        self.response = self.client.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = b'{"ok":true}'
        self.body = {
            "quote_request_id": "offer",
            "pack_id": "NET-01",
            "version": 1,
            "mobile_q": 600,
            "wallet_q": 300,
        }
        self.token = "sample-secret"

    def test_invalid_endpoint_never_discloses_input(self):
        for value in (
            "http://host:badport",
            "https://host:65536",
            "http://host:0",
            "http://host:",
            "http://[broken",
            "http://host name",
            "http://host/bad path",
            "http://host/\n",
            " http://host",
            "http://user:secret@host",
            "http://host/#secret",
            "http://host/?secret",
            "file:///tmp/data",
        ):
            with self.subTest(value=value), self.assertRaises(RuntimeError) as error:
                transport._endpoint(value)
            self.assertEqual(str(error.exception), "Invalid HP_URL")
            self.assertIsNone(error.exception.__context__)
        for value in ("https://example.test", "http://[::1]:8765", "http://localhost:8765/base/"):
            self.assertEqual(transport._endpoint(value).geturl(), value.rstrip("/"))

    def test_activation_sends_only_declared_fields_and_auth_header(self):
        self.assertEqual(transport.call("/activate", self.body, self.token), (200, {"ok": True}))
        self.factory.assert_called_once_with("127.0.0.1", 8765, timeout=2.4)
        method, target, raw, headers = self.client.request.call_args.args
        self.assertEqual((method, target), ("POST", "/demo/activate"))
        self.assertEqual(json.loads(raw), self.body)
        self.assertEqual(headers["Authorization"], "Bearer " + self.token)
        self.assertNotIn(self.token, target)
        self.assertNotIn(self.token.encode(), raw)
        self.client.close.assert_called_once()

    def test_denies_extra_fields_bad_tokens_methods_and_unrecognized_targets(self):
        for path, body, token in (
            ("/activate", dict(self.body, account_token=self.token), self.token),
            ("/activate", dict(self.body, request_id="accept"), self.token),
            ("/activate", dict(self.body, version=False), self.token),
            ("/activate", dict(self.body, wallet_q=-1), self.token),
            ("/activate", None, self.token),
            ("/account", {}, self.token),
            ("/account", None, ""),
            ("/account", None, "untrusted\r\nheader"),
            ("/account", None, "bad value"),
            ("/account", None, "sınaq"),
            ("/practice/turn", {"fixture": "split", "message": "Salam"}, self.token),
            ("/practice/report", {"session_id": "abc", "account_token": self.token}, ""),
            ("https://example.test/account", None, self.token),
        ):
            with self.subTest(path=path):
                status, out = transport.call(path, body, token)
                self.assertIn(status, (400, 401, 403))
                self.assertEqual(out, {})
        self.factory.assert_not_called()

    def test_practice_can_be_disabled_and_has_no_auth_header(self):
        fields = {"fixture": "split", "message": "Salam"}
        with patch.object(transport, "PRACTICE", False):
            self.assertEqual(transport.call("/practice/turn", fields), (403, {}))
        self.factory.assert_not_called()
        transport.call("/practice/turn", fields)
        method, target, raw, headers = self.client.request.call_args.args
        self.assertEqual((method, target), ("POST", "/demo/practice/turn"))
        self.assertEqual(json.loads(raw), fields)
        self.assertNotIn("Authorization", headers)

    def test_account_redirect_is_never_followed(self):
        self.response.status = 302
        self.response.read.return_value = b"{}"
        self.assertEqual(transport.call("/account", token=self.token), (302, {}))
        method, target, raw, headers = self.client.request.call_args.args
        self.assertEqual((method, target, raw), ("GET", "/demo/account", None))
        self.assertEqual(headers["Authorization"], "Bearer " + self.token)
        self.client.request.assert_called_once()
        self.client.close.assert_called_once()

    def test_excessive_or_malformed_reply_is_not_trusted(self):
        for raw in (b'{"ok":true}' + b" " * transport._MAX_REPLY, b'{"partial":', b"\xff"):
            self.response.read.return_value = raw
            self.assertEqual(transport.call("/account", token=self.token), (0, {}))
            self.response.read.assert_called_with(transport._MAX_REPLY + 1)

    def test_lost_connection_does_not_retry_activation(self):
        self.client.getresponse.side_effect = TimeoutError()
        self.assertEqual(transport.call("/activate", self.body, self.token), (0, {}))
        self.client.request.assert_called_once()
        self.client.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
