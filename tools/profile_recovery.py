"""Stage timings on isolated HTTP services. No production account/endpoint access.
Timings are inclusive (nested phases must not be summed). --live alone permits
paid requests; offline/mock modes clear inherited keys before importing the app.
"""
import argparse
from contextlib import ExitStack, contextmanager
from collections import defaultdict
import functools
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
def run(backend,mode):
    from tests import e2e
    from tests.load_chat import start_redis
    from kit.service import Store as Organizer
    import uvicorn
    with tempfile.TemporaryDirectory(prefix="recovery-profile-") as tmp, ExitStack() as stack:
        port=e2e.free_port();hp=f"http://127.0.0.1:{port}"
        os.environ.update(HP_URL=hp,HP_KIT=str(ROOT/"kit"),DIGICELL_STATE_DIR=tmp,DIGICELL_PRACTICE="0",
                          DIGICELL_PROVIDER="openai",DIGICELL_VECTOR_MODE="off" if mode=="offline" else "hybrid",
                          OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1")
        os.environ.pop("REDIS_URL",None)
        if mode!="live":os.environ.pop("OPENAI_API_KEY",None)
        elif not os.getenv("OPENAI_API_KEY"):raise RuntimeError("Secure OPENAI_API_KEY provisioning pending")
        class Local(e2e.Integration):
            env={k:v for k,v in os.environ.items() if k!="OPENAI_API_KEY"}
        stack.callback(Local.doClassCleanups)
        path=Path(tmp)/"event.db"
        Local.launch(["kit/service.py","--event","--db",str(path),"--port",str(port)],hp+"/account",401)
        if backend=="redis":os.environ["REDIS_URL"]=start_redis(Local,tmp)
        from digicell import api,dialogue,dialogue_ai,transport,openai_api,state
        stats=defaultdict(lambda:dict(calls=0,ms=0.0));lock=threading.Lock();rows=[]
        def record(name,began):
            with lock:
                stats[name]["calls"]+=1;stats[name]["ms"]+=(time.perf_counter()-began)*1000
        def wrap(name,fn):
            @functools.wraps(fn)
            def measured(*a,**kw):
                began=time.perf_counter()
                try:return fn(*a,**kw)
                except Exception as ex:
                    import traceback
                    frames=traceback.extract_tb(ex.__traceback__)
                    print(json.dumps({"phase":name,"error_type":type(ex).__name__,
                        "frames":[[Path(f.filename).name,f.lineno,f.name] for f in frames]}),file=sys.stderr)
                    raise
                finally:record(name,began)
            return measured
        original=transport.call
        def account_call(path,*args,**kwargs):
            return wrap("payment" if path=="/activate" else "account_service",original)(path,*args,**kwargs)
        stack.enter_context(patch.object(transport,"call",account_call))
        for module,name,label in ((dialogue_ai,"question","intent_projection"),(dialogue_ai,"plan","openai_planning"),
                                   (dialogue,"_respond","business_logic"),(dialogue,"complete_service_reply","response_generation"),
                                   (api,"_admission","admission"),(state.Store,"snapshot","session_loading")):
            stack.enter_context(patch.object(module,name,wrap(label,getattr(module,name))))
        original_update=state.Store.update
        @contextmanager
        def measured_update(self,*a,**kw):
            cm=original_update(self,*a,**kw);begin=time.perf_counter()
            value=cm.__enter__();record("session_claim",begin)
            try:yield value
            except BaseException:
                begin=time.perf_counter()
                try:
                    if not cm.__exit__(*sys.exc_info()):raise
                finally:record("session_commit",begin)
            else:
                begin=time.perf_counter()
                try:cm.__exit__(None,None,None)
                finally:record("session_commit",begin)
        stack.enter_context(patch.object(state.Store,"update",measured_update))
        for name in ("answer","evidence"):
            stack.enter_context(patch.object(dialogue.KB,name,wrap("retrieval",getattr(dialogue.KB,name))))
        if api.db.redis:
            stack.enter_context(patch.object(api.db.redis,"execute_command",wrap("redis",api.db.redis.execute_command)))
        sender=openai_api._send
        if mode=="mock":
            stack.enter_context(patch.object(dialogue.KB.ai,"enabled",True))
            sender=lambda *a,**kw: ({"intent":"faq","refs":[]},"selected",None)
        elif mode=="offline":
            # Match the missing-key transport result, without any HTTP client.
            def sender(*a,**kw):return None, "key", None
        stack.enter_context(patch.object(openai_api,"_send",wrap("openai_transport",sender)))
        route=next(r for r in api.app.routes if getattr(r,"path",None)=="/chat")
        original_endpoint=route.dependant.call
        ingress=threading.local()
        async def endpoint(*a,**kw):
            # ASGI ingress -> validated endpoint includes middleware/framework
            # dispatch. Report it together, not as pure Pydantic CPU time.
            if getattr(ingress,"start",None):record("validation_and_framework",ingress.start)
            return await original_endpoint(*a,**kw)
        route.dependant.call=endpoint
        class Observe:
            def __init__(self,app):self.app=app
            async def __call__(self,scope,receive,send):
                if scope.get("path")=="/chat":ingress.start=time.perf_counter()
                await self.app(scope,receive,send)
        api.app.add_middleware(Observe)
        port=e2e.free_port();url=f"http://127.0.0.1:{port}/chat"
        server=uvicorn.Server(uvicorn.Config(api.app,host="127.0.0.1",port=port,log_level="error",access_log=False))
        thread=threading.Thread(target=server.run,daemon=True);thread.start()
        stack.callback(thread.join,5);stack.callback(setattr,server,"should_exit",True)
        deadline=time.monotonic()+20
        while not server.started:
            if time.monotonic()>deadline:raise RuntimeError("startup timeout")
            time.sleep(.02)
        organizer=Organizer(path)
        for case in json.loads((ROOT/"kit/public.json").read_text()):
            sid=organizer.start("stage-profile",case["initial"])
            for i,t in enumerate(case["turns"],1):
                turn=organizer.turn(sid,t["message"]);stats.clear();begin=time.perf_counter()
                answer=e2e.fetch(url,turn);elapsed=(time.perf_counter()-begin)*1000
                report=organizer.inspect(sid);snapshot=dict(report["state"],purchases=report["purchases"])
                errors=[k for k,v in t["expected_after"].items() if snapshot.get(k)!=v]
                rows.append(dict(scenario=case["id"],turn=i,http_ms=round(elapsed,3),
                    stages={k:dict(calls=v["calls"],ms=round(v["ms"],3)) for k,v in stats.items()},
                    ledger_errors=errors,reply=answer["reply"],source_ids=answer["source_ids"]))
                organizer.finish(sid,turn["request_id"])
        ordered=sorted(r["http_ms"] for r in rows)
        return dict(backend=backend,mode=mode,network="isolated loopback",
                    note="inclusive stages; OpenAI mock has zero network latency and is not a live-model measurement",
                    percentiles={f"p{p}":ordered[math.ceil(len(ordered)*p/100)-1] for p in (50,95,99)},rows=rows)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--backend",choices=["sqlite","redis"],default="sqlite")
    p.add_argument("--root",type=Path,default=ROOT)
    p.add_argument("--mode",choices=["offline","mock","live"],default="offline");p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();ROOT=a.root.resolve();sys.path.insert(0,str(ROOT))
    r=run(a.backend,a.mode);a.out.write_text(json.dumps(r,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in r.items() if k!="rows"}))
    raise SystemExit(int(any(r["ledger_errors"] for r in r["rows"])))

