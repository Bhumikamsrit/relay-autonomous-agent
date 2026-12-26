"""Opt-in live-model check using operator-supplied credentials. May incur model cost."""
import json, os, tempfile, time
from pathlib import Path
from relay.engine import Engine
from relay.planner import model_timeout

def settle(e,id):
    deadline=time.monotonic()+max(120,2*model_timeout()+30)
    while time.monotonic()<deadline:
        r=e.get(id)
        if r["status"] not in ("planning","running","replanning"):return r
        time.sleep(.1)
    raise TimeoutError("Model evaluation timed out")
def main():
    if not os.getenv("RELAY_MODEL_URL") or not os.getenv("RELAY_MODEL_NAME"):raise SystemExit("Configure a trusted model first; see README. No live evaluation run.")
    cases=[
        ("arithmetic","Calculate 12 times 8 using the calculator. Do not create a report.",lambda r:any(s["tool"]=="calculate" and s["output"]=={"value":96} for s in r["steps"])),
        ("support count","Use analyze_records to count fixture tickets grouped by category. Do not create a report.",lambda r:any(s["tool"]=="analyze_records" and (s["output"] or {}).get("count")==8 and "groups" in (s["output"] or {}) for s in r["steps"])),
        ("knowledge retrieval","Search the local runbooks for payment refund. Do not create a report.",lambda r:any(s["tool"]=="search_docs" and any(d["id"]=="RB-03" for d in (s["output"] or {}).get("matches",[])) for s in r["steps"])),
    ]
    results=[]
    with tempfile.TemporaryDirectory() as tmp:
        e=Engine(Path(tmp)/"live.db")
        for name,goal,check in cases:
            start=time.monotonic();id=e.start(goal,"model");r=settle(e,id)
            if r["status"]=="awaiting_approval":
                e.decide(id,False);r=e.get(id)
            results.append({"case":name,"passed":r["status"]=="completed" and check(r),"status":r["status"],"seconds":round(time.monotonic()-start,3),"replans":r["replans"]})
        e.close()
    print(json.dumps({"scope":"Actual configured model transport, three synthetic tool tasks, no external tool approval. Model quality not generalizable.","model":os.getenv("RELAY_MODEL_NAME"),"passed":sum(c["passed"] for c in results),"total":len(results),"cases":results},indent=2))
    return 0 if all(c["passed"] for c in results) else 1
if __name__=="__main__":raise SystemExit(main())
