"""Local-only HTTP server; stdlib, no installation required."""
import argparse, json, os, importlib.util
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from .engine import Engine
from .tools import CATALOG

WEB=Path(__file__).resolve().parents[1]/"web"

def handler(engine):
    class Handler(BaseHTTPRequestHandler):
        def send(self,code,data,content_type="application/json; charset=utf-8",extra=None):
            body=json.dumps(data,ensure_ascii=False).encode() if content_type.startswith("application/json") else data
            self.send_response(code)
            self.send_header("Content-Type",content_type)
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'")
            for k,v in (extra or {}).items(): self.send_header(k,v)
            self.end_headers(); self.wfile.write(body)
        def local_host(self):
            return self.headers.get("Host","").split(":")[0] in ("127.0.0.1","localhost")
        def do_GET(self):
            if not self.local_host(): return self.send(403,{"error":"Local host required"})
            p=urlparse(self.path).path
            try:
                if p=="/api/runs": return self.send(200,engine.list())
                if p=="/api/config":
                    def aliases(key):
                        try:
                            values=json.loads(os.getenv(key,"{}"))
                            return list(values) if isinstance(values,dict) else []
                        except ValueError:return []
                    return self.send(200,{"version":"2.0","model_enabled":bool(os.getenv("RELAY_MODEL_URL") and os.getenv("RELAY_MODEL_NAME")),"model_label":os.getenv("RELAY_MODEL_LABEL","configured model"),"pages":aliases("RELAY_PAGES"),"endpoints":aliases("RELAY_ENDPOINTS"),"browser_package":importlib.util.find_spec("playwright") is not None,"tools":CATALOG})
                if p=="/api/health": return self.send(200,{"status":"ok"})
                if p.startswith("/api/runs/"):
                    parts=p.strip("/").split("/")
                    r=engine.get(parts[2])
                    if len(parts)==3: return self.send(200,r)
                    if len(parts)==4 and parts[3]=="report":
                        output=next((s["output"] for s in reversed(r["steps"]) if s["tool"]=="write_report" and s["status"]=="completed"),None)
                        if not output: raise KeyError("report")
                        return self.send(200,output["markdown"].encode(),"text/markdown; charset=utf-8",{"Content-Disposition":'attachment; filename="relay-report.md"'})
                files={"/":("index.html","text/html"),"/style.css":("style.css","text/css"),"/app.js":("app.js","text/javascript")}
                if p in files:
                    name,typ=files[p]
                    return self.send(200,(WEB/name).read_bytes(),typ+"; charset=utf-8")
                self.send(404,{"error":"Not found"})
            except KeyError: self.send(404,{"error":"Run or artifact not found"})
        def do_POST(self):
            if not self.local_host(): return self.send(403,{"error":"Local host required"})
            try:
                # Local UI only. Reject browser requests originating from another host.
                origin=self.headers.get("Origin")
                if origin and urlparse(origin).netloc != self.headers.get("Host"): return self.send(403,{"error":"Cross-origin request denied"})
                if self.headers.get("Content-Type","").split(";")[0]!="application/json": return self.send(415,{"error":"Use application/json"})
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=16000: return self.send(413,{"error":"Invalid request size"})
                obj=json.loads(self.rfile.read(length))
                if not isinstance(obj,dict): raise ValueError("Expected JSON object")
                p=urlparse(self.path).path
                if p=="/api/runs": return self.send(201,{"id":engine.start(obj.get("goal"),obj.get("mode","offline"))})
                if p.startswith("/api/runs/") and p.endswith("/decision"):
                    return self.send(200,engine.decide(p.split("/")[3],obj.get("approve"),obj.get("step_id")))
                self.send(404,{"error":"Not found"})
            except (ValueError,TypeError) as e: self.send(400,{"error":str(e)})
            except KeyError: self.send(404,{"error":"Run not found"})
    return Handler

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--port",type=int,default=8000)
    ap.add_argument("--db",default="relay.db")
    args=ap.parse_args()
    engine=Engine(args.db)
    server=ThreadingHTTPServer(("127.0.0.1",args.port),handler(engine))
    print(f"Relay running at http://127.0.0.1:{args.port}",flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__=="__main__": main()
