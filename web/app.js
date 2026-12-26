"use strict";
const $=id=>document.getElementById(id);
let current=null,last=null,busy=false,loading=false,pendingId=null,modelLabel="configured model";
const terminal=new Set(["completed","failed","rejected","interrupted"]);
function el(tag,cls,content){const n=document.createElement(tag);if(cls)n.className=cls;if(content!==undefined)n.textContent=content;return n}
function label(s){return s.replaceAll("_"," ")}
async function api(path,options){const r=await fetch(path,options);const data=await r.json();if(!r.ok)throw Error(data.error||"Request failed");return data}
function post(path,data){return api(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)})}
function goHome(){current=null;last=null;$("run").hidden=true;$("home").hidden=false;$("goal").focus();historyList()}
function setRun(id){current=id;last=null;$("home").hidden=true;$("run").hidden=false;$("run-goal").textContent="Loading task…";$("run-error").textContent="";$("artifact").hidden=true;$("approval").hidden=true;$("steps").replaceChildren();$("events").replaceChildren();$("status").textContent="Loading";refresh()}
async function historyList(){try{const runs=await api("/api/runs");const nav=$("history");nav.replaceChildren();if(!runs.length)nav.append(el("p","muted","No runs yet"));for(const r of runs){const b=el("button","history-item"+(r.id===current?" active":""));b.append(el("strong","",r.goal),el("small","",label(r.status)+" · "+new Date(r.created_at).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"})));b.onclick=()=>setRun(r.id);nav.append(b)}}catch(e){$("history").replaceChildren(el("p","muted","History unavailable"))}}
function formatJSON(v){return JSON.stringify(v,null,2)}
function detail(title,value){const d=el("details");d.append(el("summary","",title),el("pre","",formatJSON(value)));return d}
function draw(r){
 $("run-id").textContent="RUN "+r.id;$("run-goal").textContent=r.goal;
 $("run-meta").textContent=r.mode+" planner · "+new Date(r.created_at).toLocaleString();
 $("status").className="status "+r.status;$("status").textContent=label(r.status);
 const active=r.steps.filter(s=>!(r.replans && ["superseded","failed"].includes(s.status)) || r.status==="failed");
 const completed=active.filter(s=>s.status==="completed").length;
 $("progress").textContent=completed+"/"+active.length;$("step-count").textContent=r.steps.length+" steps";
 $("bar").style.width=(active.length?completed/active.length*100:0)+"%";
 $("replans").textContent=r.replans||0;
 $("attempts").textContent=r.steps.reduce((sum,s)=>sum+s.attempts,0);
 $("retries").textContent=r.events.filter(e=>e.kind==="retry").length;
 const steps=$("steps");steps.replaceChildren();if(!r.steps.length)steps.append(el("p","empty",r.status==="failed"?"No valid plan was produced.":"Planning your task…"));
 r.steps.forEach((s,i)=>{
  const item=el("article","step");const mark=el("span","step-mark "+s.status,s.status==="completed"?"✓":s.status==="failed"?"!":String(i+1));
  const c=el("div","step-content");const row=el("div","step-row");row.append(el("strong","",s.title),el("small","",label(s.status)));c.append(row,el("div","step-tool",s.tool+" · "+s.attempts+" attempt"+(s.attempts===1?"":"s")),detail("Tool arguments",s.args));if(s.dependencies?.length)c.append(el("div","step-tool","Depends on: "+s.dependencies.join(", ")));if(s.output!==null)c.append(detail("Tool output",s.output));if(s.error)c.append(el("p","muted",s.error));item.append(mark,c);steps.append(item)
 });
 const events=$("events");events.replaceChildren();for(const e of r.events){const item=el("div","event "+e.kind);item.append(el("time","",new Date(e.at).toLocaleTimeString()),el("span","",e.message));events.append(item)}
 events.scrollTop=events.scrollHeight;
 const pending=r.steps.find(s=>s.status==="awaiting_approval");$("approval").hidden=!pending;pendingId=pending?.id||null;
 if(pending){$("approval-text").textContent=pending.tool==="write_report"?"Allow Relay to save the local Markdown report?":"Allow Relay to read the configured external endpoint?";$("approval-args").textContent=formatJSON({arguments:pending.resolved_args||pending.args,destination:pending.approval_destination||undefined});$("approve").disabled=busy;$("reject").disabled=busy}
 const artifact=[...r.steps].reverse().find(s=>s.tool==="write_report"&&s.status==="completed");$("artifact").hidden=!artifact;
 if(artifact){$("report").textContent=artifact.output.markdown;$("download").href="/api/runs/"+r.id+"/report"}
 $("run-error").textContent=r.error||"";
}
async function refresh(){if(!current||loading)return;loading=true;const id=current;try{const r=await api("/api/runs/"+id);if(current!==id)return;const snapshot=JSON.stringify(r);if(snapshot!==last){last=snapshot;draw(r);historyList()}}catch(e){if(current===id)$("run-error").textContent=e.message}finally{loading=false}}
async function decide(approve){if(busy||!current)return;busy=true;$("approve").disabled=true;$("reject").disabled=true;try{await post("/api/runs/"+current+"/decision",{approve,step_id:pendingId});await refresh()}catch(e){$("run-error").textContent=e.message}finally{busy=false;$("approve").disabled=false;$("reject").disabled=false}}
$("task-form").addEventListener("submit",async e=>{e.preventDefault();const btn=e.currentTarget.querySelector("button");btn.disabled=true;$("form-error").textContent="";try{const {id}=await post("/api/runs",{goal:$("goal").value,mode:$("mode").value});setRun(id)}catch(e){$("form-error").textContent=e.message}finally{btn.disabled=false}});
document.querySelectorAll(".example").forEach(b=>b.onclick=()=>{$("goal").value=b.dataset.goal;$("goal").focus()});
$("new").onclick=goHome;$("back").onclick=goHome;$("approve").onclick=()=>decide(true);$("reject").onclick=()=>decide(false);
$("mode").onchange=()=>{$("runtime-label").textContent=$("mode").value==="model"?modelLabel:"Offline planner"};
api("/api/config").then(c=>{
 modelLabel=c.model_label||"configured model";
 if(c.model_enabled){const o=$("mode").options[1];o.disabled=false;o.textContent="Model · "+modelLabel}
 $("config-status").textContent=c.model_enabled?"Model configured":"Offline mode available";
 const area=$("config-tools");area.replaceChildren();
 area.append(el("p","muted",c.model_enabled?"Model planning and one recovery replan enabled.":"Model not configured. See README for local or remote model setup."));
 const add=(label,goal)=>{const b=el("button","ghost",label);b.onclick=()=>{$("goal").value=goal;$("goal").focus()};area.append(b)};
 for(const alias of c.pages||[]){add("Research "+alias,"research "+alias);if(c.browser_package)add("Browse "+alias,"browse "+alias)}
 for(const alias of c.endpoints||[])add("Fetch "+alias,"fetch "+alias);
 if(!(c.pages||[]).length&&!(c.endpoints||[]).length)area.append(el("p","muted","No external research or API aliases configured."));
}).catch(()=>{$("config-status").textContent="Unavailable"});
historyList();setInterval(refresh,500);
