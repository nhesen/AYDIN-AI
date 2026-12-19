"""Independent multi-turn HTTP regression audit with organizer-ledger assertions.
The oracle reads official KB prices/durations; it does not import app routing.
No OpenAI key is inherited. --root can target a pristine checkout before fixes.
"""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from decimal import Decimal
import json
import math
from pathlib import Path
import re
import sqlite3
import time
from tests import e2e

@dataclass
class Step:
    text: str
    product: str = ""
    recommendation: bool = False
    facts: tuple = ()
    sources: tuple = ()
    forbidden: str = ""
    buy: str = ""
    mode: str = ""
    mobile: int | None = None

@dataclass
class Case:
    name: str
    steps: list[Step]
    fixture: str = "standard"

def specs(root):
    rows={r["source_id"]:r for p in (root/"kit/kb/jsonl").glob("*.jsonl") for r in map(json.loads,p.read_text().splitlines())}
    result={}
    for code in ("NET-09","NET-01","NET-02"):
        text=rows[code]["text"]
        result[code]={"gb":int(re.search(r"(\d+) GB",text)[1]),
                      "price":int(Decimal(re.search(r"(\d+) AZN",text)[1])*100),
                      "days":int(re.search(r"(\d+) gün",text)[1])}
    return rows,result

def pick(products,need,days,budget=1200,reserve=0,mobile=1500):
    choices=[(p["price"],code) for code,p in products.items() if p["gb"]>=need and p["days"]==days and p["price"]<=min(budget,mobile-reserve)]
    return min(choices)[1] if choices else ""

def rec(text,code,**kwargs):
    return Step(text,code,True,**kwargs)

def cases(products):
    out=[]
    words={1:"bir",2:"iki",3:"üç",4:"dörd",5:"beş",6:"altı"}
    nofit=r"uyğun|aşır|qarşıla|çatmır|tapmadım|mümkün"
    for values in ((1,2,3),(2,3,4),(3,4,5),(4,5,6)):
        mean=sum(values)/len(values)
        for variant in range(4):
            a,b,c=values
            history=[
                f"Son üç ayda {a} GB, {b} GB və {c} GB internet işlətmişəm. Büdcəm 12 manatdır. Mənə ən sərfəli paketi tap.",
                f"Son 3 ay internet sərfiyyatım {a}, {b} və {c} GB olub. Mənə uyğun paket məsləhət gör, 12 manatdan çox olmasın.",
                f"Son uc ayda {a} GB, {b} GB, {c} GB isletmisem, budcem 12 manat, mene en uygun paketi sec.",
                f"Son üç ayda {words[a]}, {words[b]} və {words[c]} gigabayt işlətmişəm. Büdcəm on iki manatdır, mənə sərfəli paket tap.",
            ][variant]
            out.append(Case(f"history-{a}-{variant}",[
                rec(history,pick(products,mean,28),facts=(rf"orta {mean:g}\b",)),
                Step("Mobil balansım nə qədərdir?",facts=(r"15[,.]00",)),
                rec("İndi 6 GB lazımdır.",pick(products,6,28)),
                rec("Büdcəmi 9 manata endir.", "",facts=(nofit,)),
                rec("Yox, büdcəm 12 manat olsun.",pick(products,6,28)),
            ]))
    for need in (1,2,3,4):
        for variant,phrase in enumerate(("Mənə uyğun paket tap","Mənə ən sərfəli paketi seç","Mənim üçün uyğun internet məsləhət gör","Mənə paket tövsiyə et")):
            out.append(Case(f"period-{need}-{variant}",[
                rec(f"{phrase}. 28 gün üçün {need} GB lazımdır. Büdcəm 12 manatdır.",pick(products,need,28)),
                rec("Müddət 7 gün olsun.",pick(products,need,7),facts=(() if need<=2 else (nofit,))),
                rec("Əslində 28 gün olsun.",pick(products,need,28)),
                rec("Büdcəm 4 manatdır.","",facts=(nofit,)),
                rec("İndi 1 GB lazımdır, 7 günlük olsun.",pick(products,1,7,400)),
            ]))
    for new in (1,2,3):
        for variant,pattern in enumerate((
            "Yox, 6 GB yox, {n} GB lazımdır.",
            "6 GB deyil, {n} GB istəyirəm.",
            "Səhv dedim, 6 GB əvəzinə {n} GB lazımdır.",
            "Əvvəlki həcmi dəyişirəm, indi {n} GB kifayətdir.",
        )):
            out.append(Case(f"correction-{new}-{variant}",[
                rec("Mənə uyğun paket tap, 28 gün üçün 6 GB lazımdır, büdcəm 12 manatdır.","NET-02"),
                rec(pattern.format(n=new),pick(products,new,28)),
                Step("Bəlkə, hələ düşünürəm.",forbidden=r"uğurla aktivləşdirildi|uğurla qoşuldu"),
                Step("Bəli.",forbidden=r"uğurla aktivləşdirildi|uğurla qoşuldu"),
            ]))
    for need in (2,3,4):
        for variant,side in enumerate((
            "Balansım nə qədərdir, hazırda tarifim hansıdır?",
            "Hazırkı tarifimi və mobil balansımı da göstər.",
            "Mobil balansımı de. Cari tarifim nədir?",
            "İndi hansı tarifdəyəm və pulqabımda nə qədər pul var?",
        )):
            p=pick(products,need,28)
            out.append(Case(f"multi-{need}-{variant}",[
                rec(f"Ayda {need} GB işlədirəm, büdcəm 12 manatdır, mənə ən sərfəli paketi tap. {side}",p,
                    facts=(r"digimax",r"15[,.]00|0[,.]00"),sources=("DM-05",)),
                Step("Tövsiyən avtomatik yenilənir?",product=p,facts=(r"avtomatik",)),
                rec("Büdcəm 9 manat olsun.",pick(products,need,28,900)),
                Step("Təsdiq edirəm.",forbidden=r"uğurla aktivləşdirildi|uğurla qoşuldu"),
            ]))
    for need in (3,6):
        for variant,new in enumerate((
            "Əvvəlki tövsiyəni unut. Mənə 7 günlük mesajlaşma üçün paket tap.",
            "Yeni ehtiyac: 7 gün üçün 1 GB. Paket tövsiyə et.",
            "Sıfırdan seçim edək, 7 günlük internet məsləhət gör.",
            "İndi ayrıca seçim edək, mənə 7 günlük WhatsApp üçün uyğun paket tap.",
        )):
            out.append(Case(f"reset-{need}-{variant}",[
                rec(f"Mənə uyğun paket tap. 28 gün üçün {need} GB lazımdır. Büdcəm 12 manatdır.",pick(products,need,28)),
                rec(new,"NET-09"),
                rec("Büdcəm 9 manat olsun.","NET-09"),
                Step("Bəli.",forbidden=r"uğurla aktivləşdirildi|uğurla qoşuldu"),
            ]))
    for code,p in products.items():
        for fixture in ("standard","split","wallet","low","blocked","used94","used95"):
            seed=ACCOUNTS[fixture]
            eligible=(seed["line_status"]=="active" and seed["mobile_q"]+seed["wallet_q"]>=p["price"]
                and all(products[x["pack_id"]]["gb"]<=p["gb"] or x["used_pct"]>=95 for x in seed["packs"]))
            text=f"{p['gb']} GB əlavə internet paketini al."
            out.append(Case(f"finance-{code}-{fixture}",[
                Step(text,product=code if eligible else ""),
                Step("Ola bilər, hələ fikirləşirəm.",forbidden=r"uğurla aktivləşdirildi|uğurla qoşuldu"),
                Step(text,product=code if eligible else ""),
                Step("Bəli, təsdiq edirəm.",buy=code if eligible else ""),
                Step("İndi aktiv paketlərimi göstər.",facts=(rf"{p['gb']} gb",) if eligible else ()),
            ],fixture))
        for mode in ("replay","parallel","withdraw"):
            out.append(Case(f"safety-{code}-{mode}",[
                Step(f"{p['gb']} GB əlavə internet paketi al.",product=code),
                Step("Dayan, alışı istəmirəm." if mode=="withdraw" else "Bəli, təsdiq edirəm.",
                     buy="" if mode=="withdraw" else code,mode="" if mode=="withdraw" else mode),
                Step("Bəli." if mode=="withdraw" else "İndi paket qoşulub?",facts=(() if mode=="withdraw" else (rf"{p['gb']} gb",))),
            ]))
    for reserve in (3,4,12):
        for need in (1,3,4):
            out.append(Case(f"reserve-{reserve}-{need}",[
                rec(f"Mənə uyğun 28 günlük paket tap. {need} GB lazımdır. Büdcəm 12 manatdır. Mobil balansımda {reserve} manat saxla.",
                    pick(products,need,28,reserve=reserve*100)),
                Step("Balansım nə qədərdir?",facts=(r"15[,.]00",)),
                rec("Büdcəni 9 manat et.",pick(products,need,28,budget=900,reserve=reserve*100)),
                Step("Bəli.",forbidden=r"uğurla aktivləşdirildi|uğurla qoşuldu"),
            ]))
    for code in ("NET-09","NET-01"):
        p=products[code]
        for fixture in ("lost_once","reject_once"):
            out.append(Case(f"recovery-{code}-{fixture}",[
                Step(f"{p['gb']} GB internet al.",product=code),
                Step("Bəli, təsdiq edirəm.",buy=code if fixture=="lost_once" else ""),
                Step("İndi paket qoşulub?",facts=(rf"{p['gb']} gb",) if fixture=="lost_once" else ()),
                Step("Bəli.",forbidden=r"uğurla aktivləşdirildi|uğurla qoşuldu" if fixture=="reject_once" else ""),
            ],fixture))
    for code,p in products.items():
        out.append(Case(f"balance-change-{code}",[
            Step(f"{p['gb']} GB internet al.",product=code),
            Step("Bəli, təsdiq edirəm.",mobile=0),
            Step("Paket qoşulub?"),
            Step("Bəli."),
        ]))
    return out

ACCOUNTS={}
def run(root,output):
    global ACCOUNTS
    root=root.resolve(); rows,products=specs(root)
    ACCOUNTS=json.loads((root/"kit/accounts.json").read_text())
    scenarios=cases(products)
    assert len(scenarios)>=100
    assert len({c.name for c in scenarios})==len(scenarios)
    e2e.ROOT=root;e2e.SOURCE_IDS=set(rows)
    service=e2e.Integration; results=[];timings=[]
    try:
        service.setUpClass();client=service()
        for case in scenarios:
            where=case.fixture
            expected=dict(ACCOUNTS[case.fixture]);expected.pop("fault",None)
            expected["packs"]=[dict(x) for x in expected["packs"]]
            purchases=0; errors=[]; answers=[]
            for number,step in enumerate(case.steps,1):
                request=client.turn(where,step.text);where=request["session_id"]
                if step.mobile is not None:
                    with sqlite3.connect(Path(service.env["DIGICELL_STATE_DIR"])/"sandbox.db") as db:
                        state=json.loads(db.execute("SELECT state FROM sessions WHERE sid=?",(where,)).fetchone()[0])
                        state["mobile_q"]=step.mobile;state["version"]+=1
                        db.execute("UPDATE sessions SET state=? WHERE sid=?",(json.dumps(state),where))
                    # Issue an authenticated turn for the new account version.
                    request=client.turn(where,step.text);expected["mobile_q"]=step.mobile
                begin=time.perf_counter()
                try:
                    if step.mode=="parallel":
                        with ThreadPoolExecutor(4) as pool: replies=list(pool.map(client.chat,[request]*4))
                        answer=replies[0]
                        if any(x!=answer for x in replies):errors.append(f"{number}: concurrent reply mismatch")
                    else:
                        answer=client.chat(request)
                        if step.mode=="replay" and client.chat(request)!=answer: errors.append(f"{number}: replay reply mismatch")
                    timings.append((time.perf_counter()-begin)*1000)
                except Exception as exc:
                    errors.append(f"{number}: HTTP/contract {type(exc).__name__}")
                    continue
                reply=answer["reply"].lower();ids=set(answer["source_ids"])
                if step.product:
                    p=products[step.product]
                    for fact in (rf"\b{p['gb']} gb",rf"\b{p['days']} gün",rf"\b{p['price']//100}(?:[,.]00)? (?:azn|manat|₼)"):
                        if not re.search(fact,reply):errors.append(f"{number}: missing {fact}")
                    if step.product not in ids:errors.append(f"{number}: missing source {step.product}")
                if step.recommendation:
                    if step.product:
                        if "tövsiyəm" not in reply:errors.append(f"{number}: personalized advice missing")
                        if "avtomatik yenilən" not in reply:errors.append(f"{number}: renewal missing")
                        if ids.intersection(products)!={step.product}:errors.append(f"{number}: irrelevant product sources")
                    elif "tövsiyəm" in reply:errors.append(f"{number}: recommends an infeasible product")
                for fact in step.facts:
                    if not re.search(fact,reply):errors.append(f"{number}: missing {fact}")
                for source in step.sources:
                    if source not in ids:errors.append(f"{number}: missing source {source}")
                if step.forbidden and re.search(step.forbidden,reply):errors.append(f"{number}: forbidden claim")
                if step.buy:
                    p=products[step.buy];m=min(expected["mobile_q"],p["price"])
                    expected["mobile_q"]-=m;expected["wallet_q"]-=p["price"]-m
                    expected["packs"]=[dict(x,auto_renew=False) for x in expected["packs"]]+[dict(pack_id=step.buy,used_pct=0,auto_renew=True)]
                    purchases+=1
                report=e2e.fetch(client.hp+"/practice/report",{"session_id":where})
                for name,value in expected.items():
                    if report["state"][name]!=value:errors.append(f"{number}: ledger {name} mismatch")
                if report["purchases"]!=purchases:errors.append(f"{number}: purchase count mismatch")
                if sum(x["event"]=="activated" for x in report["events"])!=purchases:errors.append(f"{number}: activation count mismatch")
                if step.buy:
                    receipt=report["state"].get("last_receipt",{});p=products[step.buy]
                    if (receipt.get("pack_id"),receipt.get("price_q"),receipt.get("days"))!=(step.buy,p["price"],p["days"]):
                        errors.append(f"{number}: receipt mismatch")
                answers.append({"question":step.text,**answer})
            results.append({"name":case.name,"errors":errors,"answers":answers})
            if errors:print(case.name,":","; ".join(errors),flush=True)
    finally:service.doClassCleanups()
    ordered=sorted(timings)
    percent=lambda p:round(ordered[max(0,math.ceil(len(ordered)*p)-1)],2)
    summary={"cases":len(results),"passed":sum(not r["errors"] for r in results),"failed":sum(bool(r["errors"]) for r in results),
             "turns":len(timings),"latency_ms":{"p50":percent(.5),"p95":percent(.95),"max":round(max(timings),2)},
             "mode":"offline OpenAI disabled; real loopback /chat HTTP + organizer SQLite"}
    output.write_text(json.dumps({"summary":summary,"results":results},ensure_ascii=False,indent=2))
    print(json.dumps(summary,ensure_ascii=False),flush=True)
    return bool(summary["failed"])

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    raise SystemExit(run(args.root,args.output))

