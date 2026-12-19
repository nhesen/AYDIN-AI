"""Offline checks against the release NumPy release and CPU FAISS index."""

import json
import os
import tempfile
import threading
import unittest
from concurrent.futures import Future, ThreadPoolExecutor
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from ayla import dialogue_ai
from ayla import vector_store as vs
from ayla.knowledge import Knowledge


class CorpusTests(unittest.TestCase):
    def test_reject_private_duplicate_or_empty_corpus_before_embedding(self):
        with patch.object(vs, "embed") as embed, tempfile.TemporaryDirectory() as folder:
            for rows in ([], [("HP-01", "policy")], [("A", "one"), ("A", "two")]):
                with self.subTest(rows=rows), self.assertRaises(ValueError):
                    vs.build(rows, Path(folder) / "index.npz")
            embed.assert_not_called()
            self.assertEqual(list(Path(folder).iterdir()), [])


@unittest.skipUnless(find_spec("faiss") and find_spec("numpy"), "Optional vector dependencies missing")
class VectorTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(
            os.environ,
            AYDIN_PROVIDER="openai",
            AYDIN_VECTOR_MODE="hybrid",
            AYDIN_VECTOR_BACKEND="file",
            AYDIN_VECTOR_PATH=str(vs.DEFAULT),
            OPENAI_API_KEY="unit-test-only",
            HP_KIT="",
        )
        env.start()
        self.addCleanup(env.stop)
        http = patch.object(
            vs.http.client, "HTTPSConnection", side_effect=AssertionError("Unexpected HTTP")
        )
        self.http = http.start()
        self.addCleanup(http.stop)
        self.kb = Knowledge()
        self.store = self.kb.vectors

    def vector(self, sid):
        return self.store._index.reconstruct(self.store.ids.index(sid))

    def test_real_snapshot_public_only_and_concurrent_exact_neighbors(self):
        ids = self.store.ids
        self.assertEqual(len(ids), 153)
        self.assertEqual(set(ids), {sid for sid in self.kb.docs if not sid.startswith("HP-")})
        rows = [self.vector(sid) for sid in ids]
        with ThreadPoolExecutor(8) as pool:
            for sid, result in zip(ids, pool.map(self.store.nearest, rows), strict=True):
                self.assertEqual(result[0][0], sid)
                self.assertAlmostEqual(result[0][1], 1.0, places=5)
                self.assertTrue(all(code in ids for code, _ in result))
        self.http.assert_not_called()

    def test_changed_source_or_corrupt_snapshot_cannot_start(self):
        corpus = list(self.kb._corpus)
        sid, text = corpus[0]
        with self.assertRaisesRegex(ValueError, "stale"):
            vs.VectorStore([(sid, text + " updated"), *corpus[1:]])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "copy.npz"
            import numpy as np

            with np.load(vs.DEFAULT, allow_pickle=False) as data:
                fields = dict(data)
            np.savez(path, **{**fields, "checksum": "bad"})
            with self.assertRaisesRegex(ValueError, "[Cc]orrupt"):
                vs.VectorStore(corpus, path)
            np.savez(path, **{**fields, "ids": fields["ids"][1:]})
            with self.assertRaisesRegex(ValueError, "[Ss]ource list"):
                vs.VectorStore(corpus, path)

    def test_runtime_checks_local_pin_before_decoding(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "release.npz"
            path.write_bytes(vs.DEFAULT.read_bytes())
            pin = path.with_suffix(".sha256")
            with patch.dict(os.environ, AYDIN_VECTOR_PATH=str(path)):
                for digest in ("stale", "0" * 64):
                    pin.write_text(digest, encoding="ascii")
                    with self.assertRaises(ValueError), patch.object(vs, "decode") as decode:
                        Knowledge()
                    decode.assert_not_called()

    def test_non_finite_and_wrong_size_cannot_enter_index(self):
        import numpy as np

        corpus = self.kb._corpus[:2]
        for bad in (np.ones((2, 1)), np.full((2, vs.DIM), np.nan), np.ones((1, vs.DIM))):
            with self.assertRaises(ValueError):
                vs.decode(corpus, vs.encode(corpus, bad))

    def test_failed_refresh_never_replaces_valid_snapshot(self):
        import numpy as np

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "index.npz"
            corpus = self.kb._corpus[:49]
            rows = np.eye(len(corpus), vs.DIM, dtype="<f4")
            with patch.object(vs, "embed", side_effect=[rows[:48], rows[48:]]):
                vs.build(corpus, path)
            saved = path.read_bytes()
            for failure, error in (
                (TimeoutError(), TimeoutError),
                (np.zeros_like(rows[48:]), ValueError),
            ):
                with (
                    patch.object(vs, "embed", side_effect=[rows[:48], failure]),
                    self.assertRaises(error),
                ):
                    vs.build(corpus, path)
                self.assertEqual(path.read_bytes(), saved)
                self.assertEqual(list(path.parent.iterdir()), [path])
                self.assertEqual(vs.VectorStore(corpus, path).nearest(rows[-1])[0][0], corpus[-1][0])

    def test_concurrent_identical_cold_queries_share_one_embedding(self):
        vector = self.vector("TAR-06")
        arrived, release = threading.Event(), threading.Event()
        guard = threading.Lock()
        followers = 0

        class Rendezvous(Future):
            def result(self, timeout=None):
                nonlocal followers
                with guard:
                    followers += 1
                    if followers == 7:
                        arrived.set()
                return super().result(timeout)

        def slow_query(texts, timeout):
            if not release.wait(3):
                raise AssertionError("Owner never released")
            return [vector]

        with (
            patch.object(vs, "Future", Rendezvous),
            patch.object(vs, "embed", side_effect=slow_query) as embed,
            ThreadPoolExecutor(8) as pool,
        ):
            requests = [pool.submit(self.store.search_public, "tarif yenile") for _ in range(8)]
            try:
                self.assertTrue(arrived.wait(2))
            finally:
                release.set()
            replies = [task.result(timeout=2) for task in requests]
        self.assertEqual(len(set(replies)), 1)
        self.assertEqual(replies[0][0][0], "TAR-06")
        embed.assert_called_once()
        self.assertFalse(self.store._inflight)

    def test_lru_keeps_hashes_and_rankings_not_input_or_vectors(self):
        with patch.object(vs, "embed", return_value=[self.vector("ROAM-05")]) as embed:
            for n in range(512):
                self.store.search_public(f"rominq {n}")
            self.store.search_public("rominq 0")  # make 1 the least recently used
            self.store.search_public("rominq 512")
            self.store.search_public("rominq 0")
            self.assertEqual(embed.call_count, 513)
            self.store.search_public("rominq 1")
            self.assertEqual(embed.call_count, 514)
        self.assertEqual(len(self.store._cache), 512)
        for digest, ranked in self.store._cache.items():
            self.assertIsInstance(digest, bytes)
            self.assertEqual(len(digest), 32)
            self.assertTrue(
                all(sid in self.store.ids and isinstance(score, float) for sid, score in ranked)
            )

    def test_public_projection_only_reaches_embeddings_and_generation(self):
        state = {"account_id": "private-account", "wallet_q": 827391}
        for raw in ("DigiMax 050-555-21-81", "OTP 2525", "private@example.org"):
            self.assertIsNone(dialogue_ai.question(self.kb, raw, state))
        raw = "XTESTNAME 4739 manat büdcəyə DigiMax tarifini yeniləmək istəyirəm"
        data = dialogue_ai.question(self.kb, raw, state)
        self.assertEqual(data["previous"], [])
        with patch.object(vs, "embed", return_value=[self.vector("TAR-06")]) as embed:
            payload = dialogue_ai.payload(self.kb, data)
        embed.assert_called_once()
        self.assertEqual(embed.call_args.args[0], [data["now"]])
        wire = json.dumps(payload, ensure_ascii=False).lower()
        for secret in ("xtestname", "4739", "private-account", "827391", "unit-test-only", "hp-"):
            self.assertNotIn(secret, wire)
        body = json.loads(payload["input"])
        self.assertEqual(set(body), {"now", "previous", "evidence"})
        self.assertNotIn("evidence", data)
        self.assertTrue(1 <= len(body["evidence"]) <= 3)
        for evidence in body["evidence"]:
            self.assertIn(evidence["id"], self.store.ids)
            self.assertEqual(evidence["text"], self.kb.docs[evidence["id"]]["text"][:360])

    def test_outage_falls_back_to_public_lexical_without_poisoning_cache(self):
        projection = "tarif yenile"
        ranked = [("HP-01", 90), ("TAR-06", 7), ("TAR-07", 6), ("DM-01", 5)]
        with (
            patch.object(self.kb, "search", return_value=ranked),
            patch.object(vs, "embed", side_effect=[TimeoutError(), [self.vector("GEN-01")]]) as embed,
        ):
            self.assertEqual(self.kb.evidence(projection), ["TAR-06", "TAR-07", "DM-01"])
            self.assertFalse(self.store._cache)
            self.assertFalse(self.store._inflight)
            recovered = self.kb.evidence(projection)
            self.assertEqual(recovered[0], "TAR-06")
            self.assertIn("GEN-01", recovered)
            self.assertNotIn("HP-01", recovered)
            self.assertEqual(embed.call_count, 2)

    def test_dense_results_cannot_introduce_policy_or_unknown_documents(self):
        dense = [("HP-07", 0.99), ("UNKNOWN", 0.95), ("GEN-01", 0.9)]
        with (
            patch.object(self.store, "search_public", return_value=dense),
            patch.object(self.kb, "search", return_value=[("HP-01", 80), ("TAR-06", 3)]),
        ):
            self.assertEqual(self.kb.evidence("tarif"), ["TAR-06", "GEN-01"])

    def test_invalid_embedding_responses_are_not_indexed_or_cached(self):
        self.http.side_effect = None
        conn = self.http.return_value
        response = conn.getresponse.return_value
        response.status = 200
        for label, model, index, vector in (
            ("model", "unrecognized", 0, [1] * vs.DIM),
            ("index", vs.MODEL, 1, [1] * vs.DIM),
            ("dimension", vs.MODEL, 0, [1]),
            ("non-finite", vs.MODEL, 0, [float("nan")] * vs.DIM),
            ("zero norm", vs.MODEL, 0, [0] * vs.DIM),
        ):
            with self.subTest(label=label):
                response.read.return_value = json.dumps(
                    {"model": model, "data": [{"index": index, "embedding": vector}]}
                ).encode()
                self.assertEqual(self.store.search_public("tarif"), ())
                self.assertFalse(self.store._cache)
                self.assertFalse(self.store._inflight)
        self.assertEqual(conn.close.call_count, 5)
