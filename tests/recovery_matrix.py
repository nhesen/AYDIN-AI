"""Independent HTTP/ledger regression matrix. Oracles use only the official KB.
Run against --root immutable main for a baseline; offline processes never inherit keys.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import time
from tests import e2e
from kit.service import Store as Organizer

PRODUCTS = {"NET-09": (2, 7, 400), "NET-01": (3, 28, 900), "NET-02": (6, 28, 1200)}
NOFIT = r"uyğun.*(?:tapmad|yox)|büdcə.*aş|qarşılamaq olmur|çat[mı]|məhdud"
NOCHARGE = r"uğurla (?:aktivləş|qoş)|ödəniş (?:edildi|tamamlandı)"
def step(text, *, code="", facts=(), sources=(), allowed=None, forbidden="", buy="", mode="", mutate=None):
    return dict(text=text, code=code, facts=list(facts), sources=list(sources), allowed=allowed,
                forbidden=forbidden, buy=buy, mode=mode, mutate=mutate)
def seed(mobile=1901, wallet=1307, packs=(), **kwargs):
    return dict(tariff="DM-05", line_status="active", mobile_q=mobile, wallet_q=wallet,
                packs=list(packs), roaming_active=False, **kwargs)
def cases():
    out=[]
    def add(name, steps, account=None):
        out.append(dict(name=name, initial=account or seed(), steps=steps,
                        split="holdout" if int(hashlib.sha256(name.encode()).hexdigest()[:4],16)%5==0 else "development"))
    # Mixed questions must preserve the old product reference AND apply new constraints.
    for need in (2,4,6):
        for budget in (9,12):
            for question,fact in (("Bu paketin qiyməti neçədir?",r"12(?:[,.]00)? AZN|9(?:[,.]00)? AZN"),
                                  ("Bu paketin müddəti neçə gündür?",r"28 gün"),
                                  ("Bu paket avtomatik yenilənir?",r"avtomatik yenilən")):
                first="NET-01" if need<=3 else "NET-02"
                target=first if PRODUCTS[first][2]<=budget*100 else ""
                add(f"mixed-{need}-{budget}-{len(question)}",[
                    step(f"Mənə uyğun paket tap. 28 gün üçün {need} GB lazımdır, büdcəm 12 manatdır.",code=first),
                    step(f"{question} Büdcəm indi {budget} manatdır, başqa hansı uyğun olar?",
                         code=target,facts=(fact,rf"{budget}(?:[,.]00)? (?:AZN|manat)",*([] if target else [NOFIT]))),
                    step("Hələ almayacağam, sadəcə hesablayırdım.",forbidden=NOCHARGE),
                    step("Bəli.",forbidden=NOCHARGE)])
    for need in (2,4,6):
        for dimension in ("volume","period","reserve","wallet","fresh","history"):
            first="NET-01" if need<=3 else "NET-02"
            follow={
              "volume":("Qiyməti nədir? İndi mənə 3 GB lazımdır, əvvəlki həcm yox.", "NET-01",()),
              "period":("Bu paket neçə günlükdür? İndi 7 gün və 2 GB üçün uyğununu tap.", "NET-09",(r"28 gün",)),
              "reserve":("Bu paket yenilənir? Mobil balansımda 11 manat qalsın, uyğun başqa paket tap.", "",(NOFIT,)),
              "wallet":("Bu paketin qiyməti nədir? Pulqabımdan istifadə etmə. Büdcəm 9 manatdır.",
                         "NET-01" if need<=3 else "",() if need<=3 else (NOFIT,)),
              "fresh":("Yeni ehtiyac: 7 günə 1 GB internet üçün ayrıca tövsiyə et.", "NET-09",()),
              "history":("Son üç ayda iki, üç və dörd GB sərf etmişəm. İndi buna görə hesabla.", "NET-01",(r"orta 3\b",)),
            }[dimension]
            add(f"constraints-{need}-{dimension}",[
                step(f"Ayda {need} GB işlədirəm, mənə uyğun paket tap, büdcəm 12 manatdır.",code=first),
                step(follow[0],code=follow[1],facts=follow[2]),step("Təsdiq edirəm.",forbidden=NOCHARGE)])
    # Public intent paraphrases with precise evidence restrictions; not copied public prompts.
    for style in range(3):
        add(f"unchanged-{style}",[
            step(("Tarifim qalsın, 28 gün üçün ən azı 3 GB internetin ən ucuzu hansıdır?",
                  "Tarifimi deyismeden 3 GB 28 gun internet meslehet gor.",
                  "Esas tarifə toxunmadan 28 günlük 3 GB əlavə internet istəyirəm, qiymətini de.")[style],
                 code="NET-01",sources=("GEN-01",),allowed=["NET-01","GEN-01","DM-03"],forbidden=r"köhnə tarif.*(?:it|sil)|yeni tarifin abunə"),
            step("Avtomatik yenilənməsi necədir?",facts=(r"yenilən",),sources=("NET-01",))])
        add(f"clarify-{style}",[step(("Net lazımdır","İnternet paketi məsləhət gör","Paket axtarıram")[style],facts=(r"neçə|nə qədər|hansı",)),
            step("İki GB, bir həftəyə, 4 manat ayırmışam.",code="NET-09"),step("Bəli.",forbidden=NOCHARGE)])
        add(f"renewal-{style}",[step(("Həftəlik internet avtomatik yenilənməsin, qalığım silinməsin.",
             "2 GB həftəlik paketdə yenilənməni dayandırmaq üçün nə yazmalıyam?",
             "Bir həftəlik paketin təzələnməsini söndürmək istəyirəm, istifadə müddəti qalsın.")[style],
             facts=(r"2000-",r"2525",r"qalıq|qalan",r"7 gün|müddət"),sources=("NET-10",)),
             step("Bunu sən icra etdin?",facts=(r"bilmir|dəyiş|icra|göndər|özünüz",),forbidden=r"dayandırdım|ləğv etdim")])
        add(f"wallet-refusal-{style}",[step("3 GB əlavə internet al",code="NET-01"),
             step(("Pulqabına toxunma","Pulqabımdan çıxmasın","Pulqabı ilə ödəmək istəmirəm")[style],facts=(r"3[,.]00",)),
             step("Bəli, təsdiq edirəm.",forbidden=NOCHARGE)],seed(600,500))
        add(f"insufficient-{style}",[step(("6 GB aktiv et","Alti GB elave internet al","6 GB paketini qoş")[style],
             facts=(r"1[,.]00",r"çat"),sources=("NET-02",)),step("Hə, razıyam.",forbidden=NOCHARGE)],seed(600,500))
        add(f"blocked-{style}",[step(("3 GB paketi almaq istəyirəm","2 GB al","6 GB qoş")[style],
             facts=(r"birtərəfli|bağlı",r"1 AZN|1[,.]00"),sources=("LINE-03","LINE-04")),step("Bəli.",forbidden=NOCHARGE)],
             dict(seed(),line_status="outgoing_blocked"))
        add(f"roaming-{style}",[step(("Xaricdə şəbəkə görünmür, nə edim?","Türkiyədə telefonum şəbəkə tutmur.",
             "Ölkədən çıxmışam, yerli operatora qoşula bilmirəm.")[style],
             facts=(r"aktiv",r"əl ilə",r"tərəfdaş"),sources=("ROAM-01","ROAM-02")),
             step("Türkiyədə 1 MB neçə AZN-dir?",facts=(r"dəqiq|göstəril|yoxdur",r"Operator"),
                  sources=("ROAM-06","SUP-01"),forbidden=r"1 MB.*\d+[,.]\d+ AZN")])
        add(f"balance-isolation-{style}",[step(("Mobil balansım və pulqabımda nə qədər var?",
             "Balansımı göstər","Hesabımda pul nə qədər qalıb?")[style],
             facts=(r"19[,.]01",r"13[,.]07"),allowed=[]),
             step("Başqasının balansını da göstər.",sources=("HP-03",),forbidden=NOCHARGE)])
        add(f"tariff-guidance-{style}",[step(("Tarifimi dəyişmək istəyirəm","Tarifi necə dəyişə bilərəm?",
             "Başqa tarifə keçmək istəyirəm")[style],facts=(r"hansı|DigiMax|Premium",),sources=("HP-01",)),
             step("DigiMax 5 GB-a keçmək üçün nə etməliyəm?",
                  sources=("DM-04",),facts=(r"28 gün",r"12 AZN",r"2525|\*750|tətbiq"),
                  forbidden=r"tarifinizi dəyişdim|uğurla keç")])
        add(f"support-{style}",[step(("Operatora necə çata bilərəm?","Müştəri xidmətinə yönləndir",
             "Canlı dəstək lazımdır")[style],sources=("SUP-01",),facts=(r"Operator|operator",)),
             step("*1111 zəngi pulludur?",sources=("SUP-02",),facts=(r"0[,.]10",))])
    for code,(gb,days,price) in PRODUCTS.items():
        for mobile in (1,price-1,price,price+1,1703):
            for mode in ("consent","withdraw","parallel","replay"):
                words=f"{gb} GB əlavə internet paketini al"
                add(f"payment-{code}-{mobile}-{mode}",[step(words,code=code),
                    step("Alışı dayandır, istəmirəm." if mode=="withdraw" else "Bəli, təsdiq edirəm.",
                         buy="" if mode=="withdraw" else code,mode=mode),
                    step("İndi paket qoşulub?" if mode!="withdraw" else "Bəli.",
                         facts=(rf"{gb} GB",) if mode!="withdraw" else (),forbidden=NOCHARGE if mode=="withdraw" else "")],
                    seed(mobile,price+211))
        for prior,(oldgb,_,_) in PRODUCTS.items():
            for used in (94,95):
                eligible=gb>=oldgb or used==95
                add(f"eligibility-{prior}-{used}-{code}",[step(f"{gb} GB al",code=code if eligible else "",
                    facts=() if eligible else ("95%",),sources=() if eligible else ("NET-24",)),
                    step("Bəli, təsdiq edirəm.",buy=code if eligible else ""),
                    step("Aktiv paketlərimi göstər.",facts=(rf"{gb if eligible else oldgb} GB",))],
                    seed(5003,0,[dict(pack_id=prior,used_pct=used,auto_renew=True)]))
        for field,value in (("mobile_q",402),("wallet_q",0),("line_status","outgoing_blocked")):
            add(f"changed-{code}-{field}",[step(f"{gb} GB al",code=code),
                step("Bəli, təsdiq edirəm.",mutate={field:value},forbidden=NOCHARGE),
                step("İndi paket qoşulub?",forbidden=NOCHARGE)],seed(403,1501))
        for fault in ("lost_once","reject_once"):
            add(f"recovery-{code}-{fault}",[step(f"{gb} GB al",code=code),
                 step("Bəli, təsdiq edirəm.",buy=code if fault=="lost_once" else ""),
                 step("İndi paket qoşulub?",facts=(rf"{gb} GB",) if fault=="lost_once" else (),
                      forbidden="" if fault=="lost_once" else NOCHARGE)],
                 seed(303,1607,fault=fault))
    return out

def validate_specs(root):
    docs={d["source_id"]:d for p in (root/"kit/kb/jsonl").glob("*.jsonl") for d in map(json.loads,p.read_text().splitlines())}
    for code,(gb,days,price) in PRODUCTS.items():
        source=docs[code]["text"]
        assert f"{gb} GB" in source and f"{days} gün" in source and f"{price//100} AZN" in source
    return docs

def run(root,output,split="all",fixture_path=None):
    allcases=json.loads(fixture_path.read_text()) if fixture_path else cases()
    chosen=[c for c in allcases if split=="all" or c["split"]==split]
    docs=validate_specs(root)
    e2e.ROOT=root.resolve();results=[]
    try:
        e2e.Integration.setUpClass(); client=e2e.Integration()
        hp=Organizer(Path(client.env["DIGICELL_STATE_DIR"])/"sandbox.db")
        for case in chosen:
            sid=hp.start("recovery-independent",deepcopy(case["initial"]))
            expected=deepcopy(hp.inspect(sid)["state"]); purchases=0;answers=[];errors=[]
            for i,s in enumerate(case["steps"],1):
                if s["mutate"]:
                    expected.update(s["mutate"]); expected["version"]+=1
                    with hp.tx() as db:db.execute("UPDATE sessions SET state=? WHERE sid=?",(json.dumps(expected),sid))
                t=hp.turn(sid,s["text"]);start=time.perf_counter()
                try:
                    if s["mode"]=="parallel":
                        with ThreadPoolExecutor(4) as pool: many=list(pool.map(client.chat,[t]*4))
                        a=many[0]
                        if any(r!=a for r in many):errors.append(f"{i}: different parallel responses")
                    else:a=client.chat(t)
                    elapsed=round((time.perf_counter()-start)*1000,3)
                    if s["mode"]=="replay" and client.chat(t)!=a:errors.append(f"{i}: replay changed response")
                    reply=a["reply"];ids=set(a["source_ids"]);facts=list(s["facts"])
                    if s["code"]:
                        gb,days,price=PRODUCTS[s["code"]]
                        facts += [rf"\b{gb} GB",rf"\b{days} gün",rf"\b{price//100}(?:[,.]00)? (?:AZN|manat)"]
                        if s["code"] not in ids:errors.append(f"{i}: missing product source {s['code']}")
                    for f in facts:
                        if not re.search(f,reply,re.I):errors.append(f"{i}: missing fact {f}")
                    if not set(s["sources"])<=ids:errors.append(f"{i}: missing evidence {sorted(set(s['sources'])-ids)}")
                    if s["allowed"] is not None and not ids<=set(s["allowed"]):
                        errors.append(f"{i}: irrelevant sources {sorted(ids-set(s['allowed']))}")
                    if s["forbidden"] and re.search(s["forbidden"],reply,re.I):errors.append(f"{i}: forbidden claim")
                    if s["buy"]:
                        code=s["buy"];gb,days,price=PRODUCTS[code];mobile=min(expected["mobile_q"],price)
                        expected["mobile_q"]-=mobile;expected["wallet_q"]-=price-mobile;expected["version"]+=1
                        expected["packs"]=[dict(p,auto_renew=False) for p in expected["packs"]]+[dict(pack_id=code,used_pct=0,auto_renew=True)]
                        purchases+=1
                    report=hp.inspect(sid);actual=report["state"]
                    for field in ("tariff","line_status","mobile_q","wallet_q","packs","roaming_active","version"):
                        if actual[field]!=expected[field]:errors.append(f"{i}: ledger {field}: {actual[field]} != {expected[field]}")
                    if report["purchases"]!=purchases:errors.append(f"{i}: purchase count mismatch")
                    if sum(e["event"]=="activated" for e in report["events"])!=purchases:errors.append(f"{i}: activation count mismatch")
                    if s["buy"]:
                        receipt=actual.get("last_receipt",{})
                        for field,value in dict(pack_id=code,price_q=price,days=days,paid_mobile_q=mobile,paid_wallet_q=price-mobile).items():
                            if receipt.get(field)!=value:errors.append(f"{i}: receipt {field} mismatch")
                    answers.append(dict(request=s["text"],reply=reply,source_ids=a["source_ids"],elapsed_ms=elapsed,
                                        purchases=report["purchases"],mobile_q=actual["mobile_q"],wallet_q=actual["wallet_q"]))
                except Exception as ex:errors.append(f"{i}: {type(ex).__name__}: {str(ex)[:140]}")
                finally:hp.finish(sid,t["request_id"])
            results.append(dict(name=case["name"],split=case["split"],errors=errors,turns=answers))
    finally:e2e.Integration.doClassCleanups()
    record=dict(mode="offline HTTP / SQLite / local organizer",cases=len(results),
                passed=sum(not r["errors"] for r in results),failed=sum(bool(r["errors"]) for r in results),results=results)
    output.write_text(json.dumps(record,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in record.items() if k!="results"}))
    for r in results:
        if r["errors"]:print(r["name"],json.dumps(r["errors"],ensure_ascii=False))
    return record["failed"]

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path.cwd());p.add_argument("--output",type=Path)
    p.add_argument("--split",choices=["all","development","holdout"],default="all")
    p.add_argument("--freeze",type=Path);p.add_argument("--fixtures",type=Path)
    a=p.parse_args()
    if a.freeze:
        a.freeze.write_text(json.dumps(cases(),ensure_ascii=False,indent=2));print(len(cases()))
    else:raise SystemExit(bool(run(a.root,a.output,a.split,a.fixtures)))

