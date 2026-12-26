"""Scripted local *test double* for the chat-completions protocol. Not an LLM."""
import json, os, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from relay import planner
from relay.server import main

class DemoModel(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            request=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            goal=request["messages"][-1]["content"]
            try: context=json.loads(goal)
            except ValueError:context=None
            if isinstance(context,dict) and "execution_evidence" in context:
                steps=[planner.step("replacement","Recover calculation","calculate",{"operation":"multiply","a":planner.ref("base.value"),"b":4}),
                       planner.step("final","Generate recovery report","write_report",{"title":"Scripted recovery demonstration","sections":[{"heading":"Preserved base", "content":planner.ref("base")},{"heading":"Recovered result","content":planner.ref("replacement")},{"heading":"Scope","content":"Scripted model test double. Not LLM-generated reasoning."}]})]
            elif "recovery" in goal.lower() or "recover" in goal.lower():
                steps=[planner.step("base","Compute base value","calculate",{"operation":"add","a":2,"b":3}),planner.step("invalid","Simulate permanent calculation error","calculate",{"operation":"divide","a":1,"b":0}),planner.step("obsolete","Superseded report","write_report",{"title":"Old","sections":[{"heading":"Result","content":planner.ref("invalid")}]})]
            else:steps=[]
            body=json.dumps({"choices":[{"message":{"content":json.dumps({"steps":steps})}}]}).encode()
            self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
        except Exception:self.send_error(400)
if __name__=="__main__":
    server=ThreadingHTTPServer(("127.0.0.1",0),DemoModel)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    os.environ.update(RELAY_MODEL_URL=f"http://127.0.0.1:{server.server_port}/chat",RELAY_MODEL_NAME="relay-scripted-demo",RELAY_MODEL_LABEL="scripted demo (not AI)")
    os.environ.pop("RELAY_MODEL_KEY",None)
    print("Scripted model demo enabled. Select Model · scripted demo (not AI), and enter: Demonstrate recovery.",flush=True)
    try:main()
    finally:server.shutdown();server.server_close()
