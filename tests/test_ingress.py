"""ASGI events permit tests of body framing without a real socket or provider."""

import asyncio
import json
import unittest

from fastapi import FastAPI, Request

from digicell.ingress import IngressMiddleware

JSON = (b"content-type", b"application/json")
CHUNKED = (b"transfer-encoding", b"chunked")
PRIVATE = b"synthetic-private-marker"


def chunk(body=b"", more=False):
    return {"type": "http.request", "body": body, "more_body": more}


class IngressTests(unittest.IsolatedAsyncioTestCase):
    async def call(
        self,
        events,
        headers=(JSON,),
        *,
        inner=None,
        method="POST",
        version="1.1",
        **limits,
    ):
        self.called = False
        self.sent = []
        self.remaining = list(events)

        async def receive():
            item = self.remaining.pop(0)
            return await item() if callable(item) else item

        async def send(message):
            self.sent.append(message)

        async def endpoint(scope, read, write):
            self.called = True
            if inner:
                await inner(scope, read, write)

        scope = {
            "type": "http",
            "http_version": version,
            "method": method,
            "path": "/chat",
            "query_string": b"",
            "headers": list(headers),
        }
        await IngressMiddleware(endpoint, **limits)(scope, receive, send)

    def rejected(self, expected):
        self.assertFalse(self.called)
        start, body = self.sent
        self.assertEqual(start["status"], expected)
        self.assertEqual(dict(start["headers"])[b"cache-control"], b"no-store")
        self.assertEqual(set(json.loads(body["body"])), {"detail"})
        self.assertNotIn(PRIVATE, body["body"])

    async def test_exact_limit_chunked_replays_once_then_delegates_disconnect(self):
        raw = b"x" * 65536

        async def consume(scope, read, write):
            self.assertEqual(await read(), chunk(raw))
            self.assertEqual(await read(), {"type": "http.disconnect"})

        await self.call(
            [
                chunk(raw[:17], True),
                chunk(more=True),
                chunk(raw[17:]),
                {"type": "http.disconnect"},
            ],
            (JSON, CHUNKED),
            inner=consume,
        )
        self.assertTrue(self.called)
        self.assertFalse(self.remaining)

    async def test_real_json_with_split_utf8_and_charset(self):
        app = FastAPI()

        @app.post("/chat")
        async def handle(request: Request):
            return (await request.json())["message"]

        raw = '{"message":"Əlaqə"}'.encode()
        split = raw.index("Ə".encode()) + 1
        headers = (
            (b"Content-Type", b"Application/JSON; charset=utf-8"),
            (b"content-length", str(len(raw)).encode()),
        )
        await self.call([chunk(raw[:split], True), chunk(raw[split:])], headers, inner=app)
        start, body = self.sent
        self.assertEqual(start["status"], 200)
        self.assertEqual(json.loads(body["body"]), "Əlaqə")

    async def test_actual_size_limit_with_and_without_declared_size(self):
        for headers in (
            (JSON,),
            (JSON, CHUNKED),
            (JSON, (b"content-length", b"65536")),
        ):
            with self.subTest(headers=headers):
                await self.call([chunk(b"x" * 65536, True), chunk(PRIVATE, True), chunk()], headers)
                self.rejected(413)
                self.assertEqual(len(self.remaining), 1)
                self.assertEqual(dict(self.sent[0]["headers"])[b"connection"], b"close")

    async def test_invalid_or_oversized_length_before_body(self):
        for size in (b"-1", b"1x", b"", b"00000000000000000000001", PRIVATE, b"65537"):
            with self.subTest(size=size):
                await self.call([], (JSON, (b"Content-Length", size)))
                self.rejected(413)

    async def test_inconsistent_or_ambiguous_framing(self):
        length = (b"content-length", b"3")
        for extra in (
            (length, length),
            (length, CHUNKED),
            (JSON,),
            ((b"transfer-encoding", b"gzip"),),
        ):
            with self.subTest(headers=extra):
                await self.call([], (JSON, *extra))
                self.rejected(400)
        for body in (b"{}", b"1234"):
            await self.call([chunk(body)], (JSON, length))
            self.rejected(400)

    async def test_unsupported_body_encoding_or_media_type(self):
        for headers in (
            (),
            ((b"content-type", b"text/plain"),),
            (JSON, (b"content-encoding", b"gzip")),
        ):
            await self.call([], headers, version="2")
            self.rejected(415)
            self.assertNotIn(b"connection", dict(self.sent[0]["headers"]))

    async def test_partial_disconnect_never_starts_chat(self):
        await self.call([chunk(PRIVATE, True), {"type": "http.disconnect"}])
        self.assertFalse(self.called)
        self.assertEqual(self.sent, [])

    async def test_timeout_spans_all_chunks_but_not_application_work(self):
        async def drip():
            await asyncio.sleep(0.015)
            return chunk(b"x", True)

        await self.call([drip] * 10 + [chunk(PRIVATE)], body_timeout=0.05)
        self.rejected(408)
        self.assertTrue(self.remaining)

        async def process(scope, read, write):
            self.assertEqual(await read(), chunk(b"{}"))
            await asyncio.sleep(0.035)

        await self.call([chunk(b"{}")], inner=process, body_timeout=0.02)
        self.assertTrue(self.called)

    async def test_non_post_passes_through(self):
        await self.call([], (), method="GET")
        self.assertTrue(self.called)

    async def test_same_middleware_does_not_mix_interleaved_uploads(self):
        async def consume(scope, receive, send):
            self.assertEqual(await receive(), chunk(scope["expected"]))

        app = IngressMiddleware(consume)

        async def upload(i):
            async def receive():
                await asyncio.sleep(0)
                return events.pop(0)

            async def send(message):
                self.fail("Valid upload was rejected")

            raw = json.dumps({"client_id": i}).encode()
            events = [chunk(raw[:-2], True), chunk(raw[-2:])]
            scope = {
                "type": "http",
                "method": "POST",
                "headers": [JSON],
                "expected": raw,
            }
            await app(scope, receive, send)
            self.assertFalse(events)

        await asyncio.gather(*(upload(i) for i in range(20)))

    async def test_bounded_post_admission_and_slot_release(self):
        started, finish = asyncio.Event(), asyncio.Event()
        live = []
        sent = []

        async def endpoint(scope, read, send):
            live.append(scope["method"])
            if scope["method"] == "POST":
                started.set()
                await finish.wait()

        async def write(msg):
            sent.append(msg)

        async def read():
            return chunk(b"{}")

        async def no_body():
            self.fail("Overloaded POST reached request parsing")

        app = IngressMiddleware(endpoint, max_active=1)
        scope = {"type": "http", "method": "POST", "headers": [JSON]}
        first = asyncio.create_task(app(scope, read, write))
        await asyncio.wait_for(started.wait(), 2)
        try:
            await app(scope, no_body, write)
            self.assertEqual(sent[0]["status"], 503)
            self.assertEqual(dict(sent[0]["headers"])[b"retry-after"], b"1")
            await app(dict(scope, method="GET"), no_body, write)
            self.assertEqual(live, ["POST", "GET"])
        finally:
            finish.set()
            await first
        await app(scope, read, write)
        self.assertEqual(live, ["POST", "GET", "POST"])
