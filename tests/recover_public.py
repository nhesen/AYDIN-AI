"""Collect official public turns against isolated local services.
No production requests, secrets, request tokens or subscriber identifiers are saved.
"""
import argparse
from pathlib import Path
import json
import time
from tests import e2e
from kit.service import Store as Organizer


def snapshot(report):
    state={k:v for k,v in report["state"].items() if k not in ("account_id","last_receipt")}
    receipt=report["state"].get("last_receipt")
    if receipt:
        state["receipt"]={k:v for k,v in receipt.items() if k in ("pack_id","paid_mobile_q","paid_wallet_q","days","price_q","version")}
    state["purchases"]=report["purchases"]
    return state


def collect(root,output):
    e2e.ROOT=root.resolve()
    rows=[]
    try:
        e2e.Integration.setUpClass()
        service=e2e.Integration()
        organizer=Organizer(Path(service.env["DIGICELL_STATE_DIR"])/"sandbox.db")
        for case in json.loads((root/"kit/public.json").read_text()):
            sid=organizer.start("independent-public",case["initial"])
            for i,expected in enumerate(case["turns"],1):
                turn=organizer.turn(sid,expected["message"])
                before=snapshot(organizer.inspect(sid)); start=time.perf_counter()
                actual=e2e.fetch(service.app+"/chat",turn)
                elapsed=(time.perf_counter()-start)*1000
                after=snapshot(organizer.inspect(sid))
                row={"scenario":case["id"],"turn":i,"label":case["label"],"transaction":case["transaction"],"request":expected["message"],
                     "reference":expected["reference"],"expected":expected,"before":before,"after":after,
                     "reply":actual["reply"],"source_ids":actual["source_ids"],"elapsed_ms":round(elapsed,3)}
                rows.append(row)
                if case["replay_last"] and i==len(case["turns"]):
                    replay=e2e.fetch(service.app+"/chat",turn)
                    row["technical_replay"]={"same_response":replay==actual,"unchanged":snapshot(organizer.inspect(sid))==after}
                organizer.finish(sid,turn["request_id"])
        sid=organizer.start("mixed-correction","standard")
        for message in ("Son üç ayda 3 GB, 4 GB və 5 GB istifadə etmişəm. Büdcəm 12 manatdır. Mənə ən sərfəli paketi tap.",
                        "Bu paketin qiyməti nədir? Büdcəm indi 9 manatdır, başqa hansı uyğun olar?"):
            t=organizer.turn(sid,message);a=e2e.fetch(service.app+"/chat",t)
            rows.append({"scenario":"mixed-correction","request":message,**a,"after":snapshot(organizer.inspect(sid))})
    finally:e2e.Integration.doClassCleanups()
    output.write_text(json.dumps({"root":root.name,"mode":"offline/local/SQLite","turns":rows},ensure_ascii=False,indent=2))
    for r in rows:print(r["scenario"],r.get("turn",""),r["request"],"\n",r["reply"],"\n",r["source_ids"],r.get("elapsed_ms"))
    return rows

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();collect(a.root,a.output)

