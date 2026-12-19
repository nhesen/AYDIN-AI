"""A received refusal must block payment before its quote hold is acquired."""

import asyncio
import threading
import unittest
from unittest.mock import patch

from tests.test_duplicate_admission import post
from tests import test_payment_security_audit


class RecoveryAdmissionTests(unittest.TestCase):
    def test_first_two_overlapping_approvals_register_a_burst(self):
        harness = test_payment_security_audit.PaymentSecurityAudit()
        harness.setUp()
        self.addCleanup(harness.doCleanups)
        scope = harness.api["_admit_approval"].__globals__
        original_sleep = scope["anyio"].sleep
        entered, release = asyncio.Event(), asyncio.Event()
        async def pause_sleep(seconds):
            entered.set()
            await release.wait()
        async def exercise():
            with patch.object(scope["anyio"], "sleep", pause_sleep):
                first = asyncio.create_task(harness.api["_admit_approval"]())
                await entered.wait()
                entered.clear()
                second = asyncio.create_task(harness.api["_admit_approval"]())
                await entered.wait()
                try:
                    self.assertEqual(scope["_approvals"], 2)
                    self.assertGreater(scope["_last_burst"], float("-inf"),
                                       "Early approvals must not escape burst tracking")
                finally:
                    first.cancel();second.cancel();release.set()
                    await asyncio.gather(first,second,return_exceptions=True)
        asyncio.run(exercise())

    def test_cached_approval_does_not_enter_consent_grace(self):
        harness = test_payment_security_audit.PaymentSecurityAudit()
        harness.setUp()
        self.addCleanup(harness.doCleanups)
        sid = harness.start(mobile=600, wallet=500)
        harness.ask(sid, "3 GB al")
        turn = harness.hp.turn(sid, "Bəli, təsdiq edirəm.")
        expected = harness.api["process"](turn)
        scope = harness.api["_admission"].__globals__
        async def forbidden_wait():
            raise AssertionError("cached payment must not wait or charge")
        with patch.dict(scope, {"_admit_approval": forbidden_wait}):
            status, result = asyncio.run(post(harness.api["app"], turn))
        self.assertEqual(status, 200)
        self.assertEqual(result, expected)
        harness.ledger(sid, 1, 0, 200)

    def test_simple_approval_waits_before_admission_snapshot(self):
        harness = test_payment_security_audit.PaymentSecurityAudit()
        harness.setUp()
        self.addCleanup(harness.doCleanups)
        sid = harness.start(mobile=600, wallet=500)
        harness.ask(sid, "3 GB əlavə internet paketi al.")
        refusal = harness.hp.turn(sid, "Yox, sifarişi ləğv et.")
        approval = harness.hp.turn(sid, "Bəli, təsdiq edirəm.")
        scope = harness.api["_admission"].__globals__
        original = scope["_admission"]
        observed = []

        def observe_admission(turn):
            observed.append(turn["request_id"])
            return original(turn)

        async def exercise():
            waiting, release = asyncio.Event(), asyncio.Event()

            async def paused_grace():
                waiting.set()
                await release.wait()

            with patch.dict(scope, {"_admit_approval": paused_grace,
                                    "_admission": observe_admission}):
                accept = asyncio.create_task(post(harness.api["app"], approval))
                try:
                    await asyncio.wait_for(waiting.wait(), timeout=2)
                    observed_before_grace = approval["request_id"] in observed
                    # The withdrawal must still use the real admission path
                    # while the approval has not occupied an admission worker.
                    declined = await asyncio.wait_for(
                        post(harness.api["app"], refusal), timeout=3)
                    self.assertIn(refusal["request_id"], observed)
                    harness.ledger(sid, 0, 600, 500)
                finally:
                    release.set()
                    accepted = await asyncio.wait_for(accept, timeout=3)
            self.assertFalse(observed_before_grace,
                             "Approval snapshot ran before ingress grace")
            for status, answer in (declined, accepted):
                self.assertEqual(status, 200)
                self.assertNotIn("HP-07", answer["source_ids"])
            harness.ledger(sid, 0, 600, 500)

        asyncio.run(exercise())

    def test_received_refusal_blocks_approval_before_quote_hold(self):
        harness = test_payment_security_audit.PaymentSecurityAudit()
        harness.setUp()
        self.addCleanup(harness.doCleanups)
        sid = harness.start(mobile=600, wallet=500)
        harness.ask(sid, "3 GB əlavə internet paketi al.")
        # The simulator rotates the bearer: the refusal is expired, while the
        # adjacent approval has the current bearer, exactly as in the burst test.
        refusal = harness.hp.turn(sid, "Yox, sifarişi ləğv et.")
        approval = harness.hp.turn(sid, "Bəli, təsdiq edirəm.")
        received, release = threading.Event(), threading.Event()
        scope = harness.api["_admission"].__globals__
        original = scope["_hold_withdrawal"]

        def paused_withdrawal(turn, previous):
            if turn["request_id"] == refusal["request_id"]:
                received.set()
                if not release.wait(8):
                    raise AssertionError("Refusal barrier was not released")
            return original(turn, previous)

        async def exercise():
            decline = asyncio.create_task(post(harness.api["app"], refusal))
            accept = None
            try:
                self.assertTrue(await asyncio.to_thread(received.wait, 2))
                accept = asyncio.create_task(post(harness.api["app"], approval))
                try:
                    # Observe the real ASGI approval path with production grace
                    # values unchanged. A correct admission barrier keeps it
                    # pending until the already received refusal is released.
                    await asyncio.wait_for(asyncio.shield(accept), timeout=2)
                except asyncio.TimeoutError:
                    pass
                charged_while_refusal_waited = harness.hp.inspect(sid)["purchases"]
            finally:
                release.set()
                tasks = [decline] + ([accept] if accept is not None else [])
                results = await asyncio.wait_for(asyncio.gather(*tasks), timeout=5)
            self.assertEqual(charged_while_refusal_waited, 0,
                             "Approval charged while a received refusal awaited its quote hold")
            for status, answer in results:
                self.assertEqual(status, 200)
                self.assertNotIn("HP-07", answer["source_ids"])
            harness.ledger(sid, 0, 600, 500)

        with patch.dict(scope, {"_hold_withdrawal": paused_withdrawal}):
            asyncio.run(exercise())


if __name__ == "__main__":
    unittest.main()
