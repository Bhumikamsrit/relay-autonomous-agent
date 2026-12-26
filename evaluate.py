"""Reproducible offline evaluation; assertions are evaluated against real runs."""
import json, tempfile, time
from pathlib import Path
from relay.engine import Engine

def settle(engine,id):
    deadline=time.monotonic()+5
    while time.monotonic()<deadline:
        r=engine.get(id)
        if r["status"] not in {"planning","running","replanning"}: return r
        time.sleep(.01)
    raise TimeoutError("Run exceeded evaluation timeout")

def main():
    cases=[
        ("support report","Analyze support tickets",True,lambda r:r["status"]=="completed" and r["steps"][0]["output"]["count"]==8 and r["steps"][1]["output"]["count"]==2 and "Support operations briefing" in r["steps"][-1]["output"]["markdown"]),
        ("incident recovery","Investigate gateway incident",True,lambda r:r["status"]=="completed" and r["steps"][0]["attempts"]==2 and any(e["kind"]=="retry" for e in r["events"])),
        ("approval rejection","Analyze tickets",False,lambda r:r["status"]=="rejected" and r["steps"][-1]["output"] is None),
        ("arithmetic","Calculate 12 * 8",None,lambda r:r["status"]=="completed" and r["steps"][0]["output"]["value"]==96),
        ("permanent failure","Calculate 1 / 0",None,lambda r:r["status"]=="failed" and r["steps"][0]["attempts"]==1),
        ("unsupported intent","Book a flight",None,lambda r:r["status"]=="failed" and not r["steps"]),
        ("parallel dependency execution","Analyze support tickets",True,lambda r:r["status"]=="completed" and any(e["kind"]=="parallel" for e in r["events"]) and set(r["steps"][-1]["dependencies"])=={"overview","priority","guidance"}),
        ("knowledge retrieval","Search runbooks for payment refund",None,lambda r:r["status"]=="completed" and any(d["id"]=="RB-03" for d in r["steps"][0]["output"]["matches"])),
    ]
    results=[]
    with tempfile.TemporaryDirectory() as tmp:
        eng=Engine(Path(tmp)/"eval.db",retry_delay=.01)
        for name,goal,decision,check in cases:
            id=eng.start(goal);r=settle(eng,id)
            if decision is not None and r["status"]=="awaiting_approval": eng.decide(id,decision);r=settle(eng,id)
            results.append({"case":name,"passed":bool(check(r)),"observed_status":r["status"],"attempts":sum(s["attempts"] for s in r["steps"]),"retry_events":sum(e["kind"]=="retry" for e in r["events"])})
        eng.close()
    summary={"scope":"Synthetic fixture-based functional evaluation; not a model-quality or production benchmark.","passed":sum(r["passed"] for r in results),"total":len(results),"cases":results}
    print(json.dumps(summary,indent=2))
    return 0 if summary["passed"]==summary["total"] else 1
if __name__=="__main__": raise SystemExit(main())
