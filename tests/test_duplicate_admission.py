"""Exercise duplicate waits through ASGI, with no network or live providers."""

import asyncio
import json
import os
import runpy
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import anyio
from fastapi import FastAPI
from starlette.responses import JSONResponse

from digicell.ingress import IngressMiddleware
from kit.service import Store as Organizer
from tests.e2e import BUY


async def post(app, turn, *, caller=b"first", path="/chat"):
    body = json.dumps(turn, ensure_ascii=False).encode()
    messages = []
    uploaded = False

    async def receive():
        nonlocal uploaded
        if uploaded:
            await asyncio.Event().wait()
        uploaded = True
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(event):
        messages.append(event)

    await app(
        {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "path": path,
            "query_string": b"",
            "method": "GET" if path == "/ready" else "POST",
            "http_version": "1.1",
            "headers": [
                (b"content-type", b"application/json"),
                (b"x-test-caller", caller),
            ],
        },
        receive,
        send,
    )
    return messages[0]["status"], json.loads(b"".join(m["body"] for m in messages[1:]))


async def queued(app, count):
    async def poll():
        while sum(queue.users for queue in app._queues.values()) != count:
            await asyncio.sleep(0.001)

    await asyncio.wait_for(poll(), 2)


class DuplicateAdmissionTests(unittest.IsolatedAsyncioTestCase):
    async def test_forty_copies_leave_workers_for_other_accounts_and_readiness(self):
        # Use the real sync /chat route including its replay store. Keep the
        # first account read blocked until the unrelated responses arrive.
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(
                os.environ,
                {
                    "DIGICELL_PRACTICE": "0",
                    "DIGICELL_PROVIDER": "openai",
                    "OPENAI_API_KEY": "",
                    "DIGICELL_STATE_DIR": tmp,
                },
                clear=True,
            ),
        ):
            from digicell import dialogue, transport

            api = runpy.run_path(
                str(Path(dialogue.__file__).with_name("api.py")), run_name="digicell._check"
            )
            routes = FastAPI()
            routes.post("/chat")(api["chat"])
            routes.get("/ready")(api["readiness"])
            app = IngressMiddleware(routes)
            hp = Organizer(Path(tmp) / "organizer.sqlite3")
            first = hp.turn(hp.start("test", "split"), BUY)
            second = hp.turn(
                hp.start("test", "standard"), "Mobil balansım nə qədərdir?"
            )
            release = threading.Event()
            loop = asyncio.get_running_loop()
            entered = asyncio.Event()

            def dispatch(path, body=None, token=""):
                self.assertEqual(path, "/account")
                if token == first["account_token"]:
                    loop.call_soon_threadsafe(entered.set)
                    self.assertTrue(release.wait(6))
                return hp.account(token)

            with (
                patch.object(transport, "PRACTICE", False),
                patch.object(transport, "call", side_effect=dispatch) as upstream,
                patch.object(dialogue.KB.ai, "enabled", False),
            ):
                copies = [asyncio.create_task(post(app, first)) for _ in range(40)]
                try:
                    await queued(app, 40)
                    await asyncio.wait_for(entered.wait(), 2)
                    self.assertEqual(
                        anyio.to_thread.current_default_thread_limiter().borrowed_tokens,
                        1,
                    )
                    other, ready = await asyncio.wait_for(
                        asyncio.gather(post(app, second), post(app, {}, path="/ready")),
                        2,
                    )
                    self.assertEqual(ready, (200, {"status": "ready"}))
                    self.assertEqual(other[0], 200)
                    self.assertIn("15,00", other[1]["reply"])
                finally:
                    release.set()
                    replies = await asyncio.gather(*copies)
                self.assertTrue(all(reply == replies[0] for reply in replies))
                self.assertEqual(replies[0][0], 200)
                self.assertIn("HP-06", replies[0][1]["source_ids"])
                self.assertEqual(upstream.call_count, 2)
                self.assertFalse(app._queues)

    async def test_token_separation_and_independent_header_handling(self):
        release = asyncio.Event()
        called = []

        async def endpoint(scope, receive, send):
            caller = dict(scope["headers"])[b"x-test-caller"].decode()
            called.append(caller)
            payload = json.loads((await receive())["body"])
            if caller == "first":
                await release.wait()
            await JSONResponse({"caller": caller, "request_id": payload["request_id"]})(
                scope, receive, send
            )

        app = IngressMiddleware(endpoint)
        first = {
            "session_id": "same",
            "request_id": "same",
            "message": "hello",
            "account_token": "token-one",
        }
        owner = asyncio.create_task(post(app, first))
        await queued(app, 1)
        duplicate = asyncio.create_task(post(app, first, caller=b"copy"))
        try:
            await queued(app, 2)
            other = await asyncio.wait_for(
                post(app, dict(first, account_token="token-two"), caller=b"other"), 1
            )
            self.assertEqual(other[1]["caller"], "other")
            self.assertEqual(called, ["first", "other"])
        finally:
            release.set()
            results = await asyncio.gather(owner, duplicate)
        self.assertEqual([r[1]["caller"] for r in results], ["first", "copy"])
        self.assertFalse(app._queues)

    async def test_cancellation_timeout_and_recovery(self):
        entered, release = asyncio.Event(), asyncio.Event()
        calls = []

        async def endpoint(scope, receive, send):
            calls.append(1)
            entered.set()
            await release.wait()
            await JSONResponse({"ok": True})(scope, receive, send)

        app = IngressMiddleware(endpoint, max_active=2, duplicate_timeout=0.15)
        first = asyncio.create_task(post(app, {}))
        await asyncio.wait_for(entered.wait(), 1)
        waiting = asyncio.create_task(post(app, {}))
        await queued(app, 2)
        waiting.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await waiting
        await queued(app, 1)
        self.assertEqual((await post(app, {}))[0], 503)
        self.assertEqual(len(calls), 1)
        first.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await first
        self.assertFalse(app._queues)
        release.set()
        self.assertEqual(await post(app, {}), (200, {"ok": True}))
        self.assertEqual(len(calls), 2)
        self.assertFalse(app._queues)
