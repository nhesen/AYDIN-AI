"""An expired hybrid lookup cannot launch a subsequent paid model request."""
import os
import http.client
import threading
import unittest
from unittest.mock import patch
from digicell import dialogue_ai, openai_api, vector_store
from digicell.deadline import turn_budget
from digicell.knowledge import Knowledge


class HybridDeadlineTests(unittest.TestCase):
    def setUp(self):
        patch.dict(os.environ, DIGICELL_PROVIDER='openai', DIGICELL_VECTOR_MODE='hybrid',
                   OPENAI_API_KEY='unit-test-only').start()
        patch.object(openai_api, '_POOL', None).start()
        self.addCleanup(patch.stopall)
        self.kb = Knowledge()
        self.addCleanup(self.kb.ai._calls._executor.shutdown)
        self.http = patch('http.client.HTTPSConnection', side_effect=AssertionError('Unexpected HTTP')).start()

    def test_delayed_embedding_cannot_start_chat_after_outer_deadline(self):
        entered, release = threading.Event(), threading.Event()
        def delayed(*args, **kwargs):
            entered.set()
            release.wait(1)
            return [self.kb.vectors._index.reconstruct(0)]
        with patch.object(vector_store, 'embed', side_effect=delayed), patch.object(openai_api, '_send') as send:
            try:
                with turn_budget(0.05):
                    result = dialogue_ai.plan(self.kb, {'now':'tarif yenileme', 'previous':[]}, {})
                self.assertTrue(entered.is_set())
                self.assertIsNone(result)
            finally:
                release.set()
                self.kb.ai._calls._executor.shutdown(wait=True)
            send.assert_not_called()

    def test_expired_lookup_never_starts_embedding(self):
        with patch.object(vector_store, 'embed') as embed, turn_budget(0):
            self.assertEqual(self.kb.vectors.search_public('tarif'), ())
            embed.assert_not_called()

    def test_expired_transports_do_not_open_connections(self):
        with turn_budget(0):
            self.assertEqual(openai_api._send({}, 2, lambda value:value)[1], 'slow')
            with self.assertRaises(TimeoutError):
                vector_store.embed(['tarif'], 2)
        self.http.assert_not_called()

    def test_connect_expiry_prevents_chat_and_embedding_dispatch(self):
        # Retain stdlib request/send: a mocked request would hide implicit connect.
        now = [0.0]
        sent = []
        class Socket:
            def sendall(self, data):
                sent.append(data)
            def close(self):
                pass
        class SlowConnect(http.client.HTTPConnection):
            def connect(self):
                now[0] += 1.0
                self.sock = Socket()
        with patch('digicell.deadline.monotonic', side_effect=lambda: now[0]), \
             patch('http.client.HTTPSConnection', SlowConnect):
            with turn_budget(.05):
                self.assertEqual(openai_api._send({}, 2, lambda value:value)[1], 'slow')
            self.assertEqual(sent, [])
            with turn_budget(.05), self.assertRaises(TimeoutError):
                vector_store.embed(['tarif'], 2)
            self.assertEqual(sent, [])
