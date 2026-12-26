"""Dependency-aware bounded execution with durable checkpoints and one model replan."""
import json, sqlite3, threading, time, uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from . import planner, tools

def now(): return datetime.now(timezone.utc).isoformat(timespec="milliseconds")
def deps(s): return {ref.split(".")[0] for ref in planner.references(s["args"])}
def decorate(s):
    return {**s,"dependencies":sorted(deps(s)),"status":"queued","attempts":0,"output":None,"error":None,
            "approved":False,"requires_approval":tools.CATALOG[s["tool"]]["approval"]}

class Engine:
    def __init__(self,path,retry_delay=.3,max_parallel=3):
        self.db=sqlite3.connect(path,check_same_thread=False)
        self.lock=threading.RLock(); self.retry_delay=retry_delay;self.max_parallel=max_parallel
        self.db.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, body TEXT NOT NULL)")
        self.db.commit()
        for r in self.list():
            if r["status"] in ("planning","running","replanning"):
                r["status"]="interrupted"; self.event(r,"error","Process restarted; in-flight work was not replayed."); self.save(r)
    def close(self): self.db.close()
    def save(self,r):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO runs VALUES (?,?)",(r["id"],json.dumps(r,ensure_ascii=False,allow_nan=False)));self.db.commit()
    def get(self,id):
        with self.lock:
            row=self.db.execute("SELECT body FROM runs WHERE id=?",(id,)).fetchone()
            if not row:raise KeyError(id)
            return json.loads(row[0])
    def list(self):
        with self.lock:return [json.loads(x[0]) for x in self.db.execute("SELECT body FROM runs ORDER BY rowid DESC")]
    def event(self,r,kind,message,step_id=None):r["events"].append({"at":now(),"kind":kind,"message":message,"step_id":step_id})
    def start(self,goal,mode="offline"):
        if not isinstance(goal,str) or not 1<=len(goal.strip())<=2000:raise ValueError("Task must be 1–2000 characters")
        if mode not in ("offline","model"):raise ValueError("Unknown planner")
        r={"id":uuid.uuid4().hex[:12],"goal":goal.strip(),"mode":mode,"created_at":now(),"status":"planning","steps":[],"events":[],"error":None,"replans":0}
        self.event(r,"info","Task accepted");self.save(r)
        threading.Thread(target=self._plan,args=(r["id"],),daemon=True).start();return r["id"]
    def _plan(self,id):
        r=self.get(id)
        try:
            planned=planner.plan(r["goal"],r["mode"])
            r["steps"]=[decorate(s) for s in planned];r["status"]="running"
            self.event(r,"info",f"Validated {len(planned)}-step plan ({r['mode']})");self.save(r)
        except Exception as e:self.fail(r,str(e)[:400]);return
        self._run(id)
    def fail(self,r,message):
        r["status"]="failed";r["error"]=message;self.event(r,"error",message);self.save(r)
    def decide(self,id,approve,step_id=None):
        if type(approve) is not bool:raise ValueError("Approval must be boolean")
        with self.lock:
            r=self.get(id)
            if r["status"]!="awaiting_approval":raise ValueError("Run is not awaiting approval")
            s=next(s for s in r["steps"] if s["status"]=="awaiting_approval")
            if step_id is not None and step_id!=s["id"]:raise ValueError("Approval checkpoint changed")
            self.event(r,"approval" if approve else "error","Approved by user" if approve else "Rejected by user",s["id"])
            if approve:s["approved"]=True;s["status"]="queued";r["status"]="running"
            else:s["status"]="rejected";r["status"]="rejected"
            self.save(r)
        if approve:threading.Thread(target=self._run,args=(id,),daemon=True).start()
        return r
    def _execute(self,r,s,args):
        # Multiple workers share one run snapshot. Lock all state/event mutations.
        for attempt in range(1,4):
            with self.lock:
                s["status"]="running";s["attempts"]=attempt
                self.event(r,"tool",f"{s['tool']} · attempt {attempt}",s["id"]);self.save(r)
            try:
                if s.get("approval_destination") is not None:
                    output=tools.execute(s["tool"],args,attempt,approved_destination=s["approval_destination"])
                else:output=tools.execute(s["tool"],args,attempt)
                encoded=json.dumps(output,allow_nan=False)
                if len(encoded)>200000:raise tools.ToolError("Tool output exceeds limit")
                with self.lock:
                    s["output"]=output;s["status"]="completed";s["error"]=None
                    self.event(r,"success",f"Completed: {s['title']}",s["id"]);self.save(r)
                return
            except Exception as e:
                with self.lock:
                    s["error"]=str(e)[:400]
                    if not isinstance(e,tools.TransientError) or attempt==3:
                        s["status"]="failed";self.event(r,"error",f"{s['title']}: {s['error']}",s["id"]);self.save(r);return
                    delay=self.retry_delay*2**(attempt-1);s["status"]="retrying"
                    self.event(r,"retry",f"{e}; retry in {delay:g}s",s["id"]);self.save(r)
                time.sleep(delay)
    def _replan(self,r,failed):
        if r["mode"]!="model" or r.get("replans",0)>=1:
            self.fail(r,f"{failed['title']}: {failed['error']}");return False
        r["replans"]=1;r["status"]="replanning"
        for s in r["steps"]:
            if s["status"]=="queued":s["status"]="superseded"
        self.event(r,"replan","Requesting a replacement plan from model using prior evidence");self.save(r)
        completed=[s for s in r["steps"] if s["status"]=="completed"]
        # Only bounded evidence is sent to the configured model. No secret/config values.
        # Avoid forwarding external research content automatically to remote model.
        evidence=[{"id":s["id"],"tool":s["tool"],"output":s["output"] if s["tool"] not in ("fetch_endpoint","read_page","browser_read","write_report") else {"note":"Output retained locally; reference by ID."}} for s in completed]
        evidence.append({"failed_step":failed["id"],"tool":failed["tool"],"error":failed["error"]})
        try:
            new=planner.plan(r["goal"],"model",context=evidence,prior=[s["id"] for s in completed],reserved=[s["id"] for s in r["steps"]])
            r["steps"].extend(decorate(s) for s in new);r["status"]="running"
            self.event(r,"replan",f"Validated {len(new)} replacement steps; prior successful outputs preserved");self.save(r);return True
        except Exception as e:self.fail(r,f"Recovery plan failed: {str(e)[:300]}");return False
    def _run(self,id):
        r=self.get(id)
        try:
            while True:
                outputs={s["id"]:s["output"] for s in r["steps"] if s["status"]=="completed"}
                queued=[s for s in r["steps"] if s["status"]=="queued"]
                if not queued:
                    r["status"]="completed";self.event(r,"success","Execution plan completed");self.save(r);return
                ready=[s for s in queued if deps(s)<=outputs.keys()]
                if not ready:self.fail(r,"No dependency-ready steps remain");return
                # Only read-only/no-approval steps execute together. Gated steps execute alone.
                pure=[s for s in ready if not s["requires_approval"]]
                batch=pure[:self.max_parallel] if pure else ready[:1]
                if len(batch)>1:
                    self.event(r,"parallel",f"Running {len(batch)} independent steps in parallel");self.save(r)
                work=[]
                for s in batch:
                    try:
                        args=planner.resolve(s["args"],outputs)
                        if s["requires_approval"] and not s["approved"]:
                            # Show the exact resolved arguments and destination before approval.
                            s["resolved_args"]=args
                            if s["tool"]=="fetch_endpoint": 
                                try:s["approval_destination"]=tools.endpoint_destination(args["alias"])
                                except Exception:s["approval_destination"]=None
                            elif s["tool"] in ("read_page","browser_read"):
                                from .research import destination
                                try:s["approval_destination"]=destination(args["alias"])
                                except Exception:s["approval_destination"]=None
                            s["status"]="awaiting_approval";r["status"]="awaiting_approval"
                            self.event(r,"approval",f"Approval required: {s['title']}",s["id"]);self.save(r);return
                        if s["requires_approval"]:
                            if args!=s.get("resolved_args",args):raise ValueError("Approved arguments changed")
                            if s["tool"] in ("fetch_endpoint","read_page","browser_read") and not s.get("approval_destination"):
                                raise tools.ToolError("Destination not configured at approval")
                        work.append((s,args))
                    except Exception as e:
                        s["status"]="failed";s["error"]=str(e)[:400];self.event(r,"error",s["error"],s["id"]);self.save(r)
                with ThreadPoolExecutor(max_workers=self.max_parallel) as pool:
                    futures=[pool.submit(self._execute,r,s,args) for s,args in work]
                    for f in futures:f.result()
                failed=next((s for s in batch if s["status"]=="failed"),None)
                if failed and not self._replan(r,failed):return
        except Exception as e:self.fail(r,str(e)[:400])
