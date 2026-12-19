"""Offline browser checks plus direct organizer ledger verification.
Requires Playwright + Chromium. Optional --preload for environment browser setup.
"""
import argparse
import json
from pathlib import Path
import sqlite3
import subprocess
from tests.e2e import Integration


def run(preload=None):
    try:
        Integration.setUpClass()
        command = ["node"]
        if preload:
            command.extend(["-r", str(Path(preload).resolve())])
        command.append("tests/signs_browser.cjs")
        env = dict(Integration.env, UI_PORT=Integration.app.rsplit(":", 1)[1])
        subprocess.run(command, env=env, check=True, timeout=240)
        with sqlite3.connect(Path(env["DIGICELL_STATE_DIR"]) / "sandbox.db") as db:
            orders = db.execute("SELECT sid FROM orders").fetchall()
            assert len(orders) == 1, "Avatar replay must not create purchases"
            sid = orders[0][0]
            state = json.loads(db.execute("SELECT state FROM sessions WHERE sid=?", (sid,)).fetchone()[0])
            assert (state["mobile_q"], state["wallet_q"], len(state["packs"])) == (0, 200, 1)
            assert state["packs"][0]["pack_id"] == "NET-01"
            assert db.execute("SELECT count(*) FROM events WHERE kind='activated'").fetchone()[0] == 1
            for other, raw in db.execute("SELECT sid,state FROM sessions"):
                if other != sid:
                    account = json.loads(raw)
                    assert (account["mobile_q"], account["wallet_q"], account["packs"]) == (600, 500, [])
        print("Organizer ledger: exactly one explicit NET-01 purchase; mobile 0, wallet 200 qəpik; other sessions unchanged.")
    finally:
        Integration.doClassCleanups()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preload")
    run(parser.parse_args().preload)

