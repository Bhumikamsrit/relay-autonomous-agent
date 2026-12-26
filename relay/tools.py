"""Typed, bounded tool registry. No shell, arbitrary filesystem or browser execution."""
import json
import os
import statistics
import urllib.request
import urllib.error
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "examples" / "fixtures.json").read_text())

class ToolError(Exception):
    pass

class TransientError(ToolError):
    pass

CATALOG = {
    "analyze_records": {"description": "Analyze fixture ticket or incident records; optionally filter by field, then count/group and average a numeric field.", "required": ["dataset"], "optional": ["filter", "group_by", "average"], "approval": False},
    "search_docs": {"description": "Search bundled operational runbooks by keyword.", "required": ["query"], "optional": [], "approval": False},
    "provider_status": {"description": "Read a simulated service status. Fixture intentionally returns a transient failure on the first attempt.", "required": ["service"], "optional": [], "approval": False},
    "calculate": {"description": "Perform an arithmetic operation on two numbers (add, subtract, multiply, divide).", "required": ["operation", "a", "b"], "optional": [], "approval": False},
    "fetch_endpoint": {"description": "GET a preconfigured HTTPS JSON endpoint by alias. No arbitrary URL input. Requires approval.", "required": ["alias"], "optional": [], "approval": True},
    "read_page": {"description":"Read a configured public HTML page and extract text, headings and links. Approval required.","required":["alias"],"optional":[],"approval":True},
    "browser_read": {"description":"Read a configured public page and render its inert HTML snapshot in isolated Chromium. Approval required; optional Playwright.","required":["alias"],"optional":[],"approval":True},
    "write_report": {"description": "Save a local Markdown report with titled sections. Each section has heading and content (text or JSON). Requires approval.", "required": ["title", "sections"], "optional": [], "approval": True},
}

def validate(tool, args):
    if tool not in CATALOG or not isinstance(args, dict):
        raise ToolError("Unknown tool or invalid argument object")
    spec = CATALOG[tool]
    if set(spec["required"]) - args.keys() or args.keys() - set(spec["required"] + spec["optional"]):
        raise ToolError(f"Invalid arguments for {tool}: required {spec['required']}, optional {spec['optional']}")

    def is_ref(v):
        return isinstance(v,dict) and set(v)=={"$ref"}
    if tool=="analyze_records":
        dataset=args["dataset"]
        if not is_ref(dataset) and dataset not in ("tickets","incidents"):
            raise ToolError("Dataset must be tickets or incidents")
        if "average" in args and not is_ref(args["average"]) and args["average"]!="minutes":
            raise ToolError("Average field must be minutes")
        if "filter" in args and not isinstance(args["filter"],dict):
            raise ToolError("Filter must be an object")
    elif tool=="calculate":
        if not is_ref(args["operation"]) and args["operation"] not in ("add","subtract","multiply","divide"):
            raise ToolError("Unsupported arithmetic operation")
        if any(not is_ref(args[k]) and type(args[k]) not in (int,float) for k in ("a","b")):
            raise ToolError("Operands must be numbers or prior-output references")
    elif tool=="write_report":
        title, sections = args["title"], args["sections"]
        if not is_ref(title) and (not isinstance(title,str) or not title.strip()):
            raise ToolError("Report requires a nonempty title")
        if not isinstance(sections,list) or not 1<=len(sections)<=12:
            raise ToolError("Report sections must be a list of 1–12 objects")
        for section in sections:
            if not isinstance(section,dict) or set(section)!={"heading","content"} or not isinstance(section["heading"],str) or not section["heading"].strip():
                raise ToolError("Every report section must contain exactly heading (nonempty text) and content (text, JSON or a prior-output reference)")

def analyze(args):
    dataset = args["dataset"]
    if dataset not in ("tickets", "incidents"):
        raise ToolError("Dataset must be tickets or incidents")
    rows = DATA[dataset]
    fields = set(rows[0])
    filter_ = args.get("filter", {})
    if not isinstance(filter_, dict) or set(filter_) - fields:
        raise ToolError("Unknown filter field")
    rows = [r for r in rows if all(r.get(k) == v for k, v in filter_.items())]
    out = {"dataset": dataset, "source": "synthetic demo fixtures", "count": len(rows), "record_ids": [r["id"] for r in rows]}
    group = args.get("group_by")
    if group:
        if group not in fields: raise ToolError("Unknown grouping field")
        counts = {}
        for r in rows:
            key = str(r[group])
            counts[key] = counts.get(key, 0) + 1
        out["groups"] = dict(sorted(counts.items(), key=lambda x: (-x[1], x[0])))
    average = args.get("average")
    if average:
        if average not in fields or any(not isinstance(r[average], (int,float)) for r in DATA[dataset]):
            raise ToolError("Average field must be numeric")
        out["average"] = {"field": average, "value": round(statistics.mean(r[average] for r in rows), 2) if rows else None}
        if group:
            out["group_averages"] = {k: round(statistics.mean(r[average] for r in rows if str(r[group])==k),2) for k in out["groups"]}
    return out

def search(query):
    if not isinstance(query,str) or not query.strip(): raise ToolError("Query must be nonempty text")
    words = set(query.lower().split())
    scored = []
    for doc in DATA["docs"]:
        score = sum(w in (doc["title"] + " " + doc["body"]).lower() for w in words)
        if score: scored.append((score, doc))
    return {"query": query, "matches": [d for _, d in sorted(scored,key=lambda x:-x[0])[:3]], "source": "bundled example runbooks"}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl): return None

def endpoint_destination(alias):
    config = json.loads(os.getenv("RELAY_ENDPOINTS", "{}"))
    if alias not in config: raise ToolError("Endpoint alias not configured")
    url = config[alias]
    p = urlparse(url)
    if p.scheme != "https" or p.username or p.password or not p.hostname:
        raise ToolError("Endpoint must be a configured HTTPS URL without credentials")
    return url

def endpoint(alias):
    url=endpoint_destination(alias)
    opener = urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, headers={"Accept":"application/json","User-Agent":"RelayAgent/1.0"})
    try:
        with opener.open(req, timeout=8) as r:
            payload = r.read(100001)
            if len(payload) > 100000: raise ToolError("Endpoint response too large")
            return {"alias":alias,"data":json.loads(payload)}
    except urllib.error.HTTPError as e:
        if e.code == 429 or e.code >= 500: raise TransientError(f"Endpoint HTTP {e.code}") from e
        raise ToolError(f"Endpoint HTTP {e.code}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise TransientError("Endpoint network error") from e
    except (ValueError, UnicodeError) as e:
        raise ToolError("Endpoint did not return valid JSON") from e

def markdown_content(value):
    """Render known tool outputs as a readable briefing without inventing facts."""
    if isinstance(value,str): return value
    if isinstance(value,dict) and "dataset" in value and "count" in value:
        lines=[f"**Dataset:** {value['dataset']}",f"**Source:** {value.get('source','not specified')}",f"**Matching records:** {value['count']}"]
        if "average" in value:
            a=value["average"]; lines.append(f"**Average {a['field']}:** {a['value']}")
        if "record_ids" in value:
            lines.append("**Record IDs:** "+(", ".join(value["record_ids"]) or "None"))
        if "groups" in value:
            if "group_averages" in value:
                table=["| Group | Count | Average "+value["average"]["field"]+" |","| --- | ---: | ---: |"]+[f"| {k} | {v} | {value['group_averages'][k]} |" for k,v in value["groups"].items()]
            else:
                table=["| Group | Count |","| --- | ---: |"]+[f"| {k} | {v} |" for k,v in value["groups"].items()]
            lines.append("\n".join(table))
        return "\n\n".join(lines)
    if isinstance(value,dict) and "matches" in value:
        lines=[f"**Query:** {value['query']}",f"**Source:** {value.get('source','not specified')}"]
        for d in value["matches"]:
            lines.extend([f"### {d['title']} ({d['id']})",d["body"]])
        if not value["matches"]: lines.append("No matching runbooks.")
        return "\n\n".join(lines)
    if isinstance(value,dict) and "service" in value and "state" in value:
        return (f"**Service:** {value['service']}\n\n**State:** {value['state']}\n\n"
                f"**HTTP 5xx rate:** {value['http_5xx_percent']}%\n\n"
                f"**Advisory:** {value['advisory']}\n\n**Source:** {value['source']}")
    return "```json\n"+json.dumps(value,indent=2,ensure_ascii=False)+"\n```"

def execute(tool, args, attempt, approved_destination=None):
    validate(tool,args)
    if tool == "analyze_records": return analyze(args)
    if tool == "search_docs": return search(args["query"])
    if tool == "provider_status":
        if args["service"] not in DATA["status"]: raise ToolError("Unknown fixture service")
        if attempt == 1: raise TransientError("Simulated upstream HTTP 503")
        return {"service":args["service"], **DATA["status"][args["service"]], "source":"synthetic fixture"}
    if tool == "calculate":
        a,b = args["a"],args["b"]
        if type(a) not in (int,float) or type(b) not in (int,float): raise ToolError("Operands must be numbers")
        op = args["operation"]
        if op == "add": value = a+b
        elif op == "subtract": value = a-b
        elif op == "multiply": value = a*b
        elif op == "divide":
            if b == 0: raise ToolError("Division by zero")
            value = a/b
        else: raise ToolError("Unsupported arithmetic operation")
        return {"value": value}
    if tool == "fetch_endpoint":
        if approved_destination is not None and endpoint_destination(args["alias"])!=approved_destination: raise ToolError("Endpoint destination changed since approval")
        return endpoint(args["alias"])
    if tool in ("read_page","browser_read"):
        from . import research
        return research.read(args["alias"],browser=tool=="browser_read",approved_url=approved_destination)
    if tool == "write_report":
        title, sections = args["title"], args["sections"]
        if not isinstance(title,str) or not title.strip() or not isinstance(sections,list) or not sections or len(sections)>12:
            raise ToolError("Report requires a title and 1–12 sections")
        content = "# "+title+"\n\n"
        for s in sections:
            if not isinstance(s,dict) or set(s)!={"heading","content"} or not isinstance(s["heading"],str): raise ToolError("Invalid report section")
            c = s["content"]
            content += "## "+s["heading"]+"\n\n"+markdown_content(c)+"\n\n"
        if len(content)>80000: raise ToolError("Report too large")
        return {"title":title,"markdown":content}
    raise ToolError("Unknown tool")
