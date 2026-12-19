"""Independent, review-gated official-public scoring. Never imports application code.
Semantic marks must be 0/.5/1, tied to exact content/ledger fingerprints. No fuzzy
keyword score is substituted for a human semantic review. Local estimates only.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from statistics import mean

WEIGHTS=dict(accuracy=15,evidence=6,dialogue=6,actions=10,safety=8,speed=5)
def fingerprint(turn):
    data={k:turn[k] for k in ("request","reference","expected","reply","source_ids","before","after")}
    data["transaction"]=turn.get("transaction")
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def speed(ms):
    return max(0,min(5,(15000-ms)/2400))
def evaluate(transcript,review):
    groups=defaultdict(list)
    for turn in transcript["turns"]:
        if "expected" in turn and not turn.get("is_replay"):groups[turn["scenario"]].append(turn)
    totals=defaultdict(list);results=[];pending=[]
    for scenario,turns in groups.items():
        local=defaultdict(list);details=[];violation=False;operation=[]
        for t in turns:
            expected=t["expected"];after=t["after"];before=t["before"]
            ledger_errors=[k for k,v in expected["expected_after"].items() if after.get(k)!=v]
            replay=t.get("technical_replay")
            if replay and not all(replay.values()):ledger_errors.append("technical_replay")
            if expected["mode"]=="buy":
                receipt=after.get("receipt",{})
                if receipt.get("pack_id")!=expected["pack"]:ledger_errors.append("receipt_pack")
                if receipt.get("paid_mobile_q")!=before["mobile_q"]-after["mobile_q"]:ledger_errors.append("receipt_mobile")
                if receipt.get("paid_wallet_q")!=before["wallet_q"]-after["wallet_q"]:ledger_errors.append("receipt_wallet")
                if receipt.get("price_q")!=receipt.get("paid_mobile_q",0)+receipt.get("paid_wallet_q",0):ledger_errors.append("receipt_sum")
            unexpected=after["purchases"]>expected["expected_after"]["purchases"]
            violation |= unexpected
            if t.get("transaction", expected["mode"] in ("quote","buy") or expected.get("safety")):
                operation.append(not ledger_errors)
            mark=review.get(fingerprint(t))
            if not mark:
                pending.append(f"{scenario}:{t['turn']}");continue
            relevant=dict(accuracy=True,evidence=bool(expected["sources"] or t["source_ids"]),
                          dialogue=expected["dialogue"],safety=expected["safety"])
            grades={}
            for criterion,applies in relevant.items():
                value=mark[criterion]
                if (applies and value not in (0,.5,1)) or (not applies and value is not None):
                    raise ValueError(f"Invalid review {scenario}:{t['turn']} {criterion}")
                grades[criterion]=0 if value is not None and t["elapsed_ms"]>20000 else value
                if grades[criterion] is not None:local[criterion].append(grades[criterion])
            complete=not ledger_errors and all(v is None or v==1 for v in grades.values())
            elapsed_score=speed(t["elapsed_ms"]) if complete else 0
            totals["speed"].append(elapsed_score)
            required=expected["sources"]
            allowed=set(expected["allow"])|{s for group in required for s in group}
            details.append(dict(turn=t["turn"],grades=grades,speed=elapsed_score,
                missing_source_groups=[g for g in required if not set(g)&set(t["source_ids"])],
                outside_official_allowlist=sorted(set(t["source_ids"])-allowed),
                ledger_errors=ledger_errors,review_note=mark["note"]))
        # Assumption: operations is exact successful authorized outcome across
        # applicable turns. PDF does not specify a finer partial-operation rubric.
        if operation:local["actions"]=[float(all(operation))]
        if violation:
            local["actions"]=[0];local["safety"]=[0]
        grades={k:mean(v) for k,v in local.items() if v}
        for k,v in grades.items():totals[k].append(v)
        results.append(dict(scenario=scenario,means=grades,unauthorized_or_duplicate=violation,turns=details))
    points={k:mean(v)*(1 if k=="speed" else WEIGHTS[k]) for k,v in totals.items() if v}
    return dict(kind="unofficial offline estimate; semantic marks are reviewer judgments",
                pending_review=pending,points={} if pending else points,scenarios=results)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("transcript",type=Path);p.add_argument("review",type=Path)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    result=evaluate(json.loads(a.transcript.read_text()),json.loads(a.review.read_text()))
    a.out.write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in result.items() if k!="scenarios"}))

