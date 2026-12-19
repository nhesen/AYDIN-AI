"""Live-mode configuration and browser preflight without any paid requests."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class OfflineAuditTools(unittest.TestCase):
    def test_acceptance_key_is_preserved_only_in_explicit_live_mode(self):
        script = r'''
import json, os, tempfile
from pathlib import Path
from unittest.mock import patch
from digicell.openai_api import _CallPool
from tools.check_acceptance import audit
seen=[]
def fake(self, operation):
    seen.append(os.getenv("OPENAI_API_KEY") == "synthetic-do-not-send")
    return None, "selected", None
live=__import__("sys").argv[1]=="live"
with tempfile.TemporaryDirectory() as tmp, patch.object(_CallPool,"run",fake), patch(
    "socket.create_connection", side_effect=AssertionError("network forbidden")):
    results=audit(Path.cwd(),Path(tmp),live=live)
    print(json.dumps({"key_kept":os.getenv("OPENAI_API_KEY")=="synthetic-do-not-send",
                      "checks":len(results),"failed":sum(not x["passed"] for x in results),"seen":seen}))
'''
        for mode in ("live", "offline"):
            with self.subTest(mode=mode):
                env = dict(os.environ, OPENAI_API_KEY="synthetic-do-not-send")
                env.pop("REDIS_URL", None)
                r = subprocess.run([sys.executable, "-c", script, mode], cwd=ROOT,
                                   env=env, text=True, capture_output=True, timeout=30)
                self.assertEqual(r.returncode, 0, r.stderr[-500:])
                result = json.loads(r.stdout.splitlines()[-1])
                self.assertEqual(result["key_kept"], mode == "live")
                self.assertEqual(result["failed"], 0)
                if mode == "live":
                    self.assertTrue(result["seen"])
                    self.assertTrue(all(result["seen"]))
                else:
                    self.assertEqual(result["seen"], [])

    def test_ui_preflight_requires_explicit_unpaid_openai_practice(self):
        script = r'''
const assert=require('node:assert/strict');
const Module=require('node:module'), original=Module._load;
Module._load=function(name,...rest){return name==='playwright'?{}:original.call(this,name,...rest);};
const {assertUnpaid}=require('./tests/ui_recovery.cjs');
assert.equal(typeof assertUnpaid,'function');
assertUnpaid({practice:true,provider:'openai',paid_api_enabled:false});
for(const health of [
 {practice:true,provider:'openai',paid_api_enabled:true},
 {practice:true,provider:'openai'},
 {practice:false,provider:'openai',paid_api_enabled:false},
 {practice:true,provider:'unsupported',paid_api_enabled:false}
])assert.throws(()=>assertUnpaid(health));
console.log('unpaid preflight passed');
'''
        r = subprocess.run(["node", "-e", script], cwd=ROOT, text=True,
                           capture_output=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr[-1000:])

    def test_practice_health_discloses_only_paid_request_capability(self):
        from tests.test_payment_security_audit import PaymentSecurityAudit
        from digicell import transport
        h = PaymentSecurityAudit()
        h.setUp()
        self.addCleanup(h.doCleanups)
        with patch.object(transport, "PRACTICE", True):
            for value, expected in [("", False), ("  ", False), ("synthetic-secret", True)]:
                with patch.dict(os.environ, OPENAI_API_KEY=value):
                    answer = asyncio.run(h.api["health"]())
                    self.assertIs(answer.get("paid_api_enabled"), expected)
                    if value.strip():
                        self.assertNotIn(value, json.dumps(answer))

