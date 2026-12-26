"""Deterministic tests covering the actual orchestration and tool boundaries."""
import tempfile, time, unittest, json, threading, urllib.request, urllib.error
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from relay.engine import Engine
from relay import planner, tools
from relay.server import handler

def wait(engine,id,statuses,timeout=4):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        r=engine.get(id)
        if r["status"] in statuses: return r
        time.sleep(.01)
    raise AssertionError(engine.get(id))

class RelayTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/"test.db"
        self.engine=Engine(self.path,retry_delay=.01)
    def tearDown(self):
        self.engine.close(); self.temp.cleanup()
    def test_ticket_report_approval_and_content(self):
        id=self.engine.start("Analyze support tickets")
        before=wait(self.engine,id,{"awaiting_approval"})
        self.assertEqual(before["steps"][0]["output"]["count"],8)
        self.assertEqual(before["steps"][1]["output"]["count"],2)
        self.assertIsNone(before["steps"][-1]["output"])
        self.engine.decide(id,True)
        r=wait(self.engine,id,{"completed"})
        self.assertIn("Support operations briefing",r["steps"][-1]["output"]["markdown"])
    def test_transient_recovery(self):
        id=self.engine.start("Investigate gateway incident")
        r=wait(self.engine,id,{"awaiting_approval"})
        self.assertEqual(r["steps"][0]["attempts"],2)
        self.assertEqual(sum(e["kind"]=="retry" for e in r["events"]),1)
        self.engine.decide(id,True)
        wait(self.engine,id,{"completed"})
    def test_rejected_action(self):
        id=self.engine.start("Analyze tickets")
        wait(self.engine,id,{"awaiting_approval"})
        self.engine.decide(id,False)
        r=self.engine.get(id)
        self.assertEqual(r["status"],"rejected")
        self.assertIsNone(r["steps"][-1]["output"])
        with self.assertRaises(ValueError): self.engine.decide(id, True)
    def test_permanent_failure_not_retried(self):
        id=self.engine.start("Calculate 10 / 0")
        r=wait(self.engine,id,{"failed"})
        self.assertEqual(r["steps"][0]["attempts"],1)
        self.assertIn("Division by zero",r["error"])
    def test_retry_exhaustion(self):
        with patch("relay.engine.tools.execute",side_effect=tools.TransientError("unavailable")):
            id=self.engine.start("Investigate gateway incident")
            r=wait(self.engine,id,{"failed"})
            self.assertEqual(r["steps"][0]["attempts"],3)
            self.assertEqual(sum(e["kind"]=="retry" for e in r["events"] if e["step_id"]=="status"),2)
    def test_invalid_plan_no_tools(self):
        with self.assertRaises(ValueError):
            planner.check([planner.step("x","bad","calculate",{"a":{"$ref":"later"},"b":1,"operation":"add"})])
        with self.assertRaises(tools.ToolError):
            planner.check([planner.step("x","bad","shell",{})])
    def test_unsupported_request_explicit(self):
        id=self.engine.start("Book a flight")
        r=wait(self.engine,id,{"failed"})
        self.assertEqual(r["steps"],[])
        self.assertIn("Offline planner",r["error"])
    def test_persistence_and_pending_approval(self):
        id=self.engine.start("Analyze support tickets")
        wait(self.engine,id,{"awaiting_approval"})
        second=Engine(self.path)
        try:
            self.assertEqual(second.get(id)["status"],"awaiting_approval")
            second.decide(id,True)
            wait(second,id,{"completed"})
        finally: second.close()
    def test_restart_marks_interrupted(self):
        id=self.engine.start("Calculate 1 + 1")
        r=wait(self.engine,id,{"completed"})
        r["status"]="running"; self.engine.save(r)
        second=Engine(self.path)
        try: self.assertEqual(second.get(id)["status"],"interrupted")
        finally: second.close()
    def test_endpoint_gate_without_config(self):
        id=self.engine.start("fetch unknown")
        wait(self.engine,id,{"awaiting_approval"})
        with patch.dict("os.environ",{"RELAY_ENDPOINTS":"{}"}):
            self.engine.decide(id,True)
            r=wait(self.engine,id,{"failed"})
        self.assertIn("not configured",r["error"])
    def test_model_plan_validation_mock(self):
        payload={"choices":[{"message":{"content":json.dumps({"steps":[planner.step("x","Compute","calculate",{"a":2,"b":3,"operation":"multiply"})]})}}]}
        class Fake:
            def __enter__(self): return self
            def __exit__(self,*_): pass
            def read(self,*_): return json.dumps(payload).encode()
        with patch.dict("os.environ",{"RELAY_MODEL_URL":"https://example.invalid/chat","RELAY_MODEL_NAME":"test"}),patch("urllib.request.build_opener") as opener:
            opener.return_value.open.return_value=Fake()
            id=self.engine.start("multiply numbers","model")
            r=wait(self.engine,id,{"completed"})
        self.assertEqual(r["steps"][0]["output"]["value"],6)
    def test_api_integration(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),handler(self.engine))
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        base=f"http://127.0.0.1:{server.server_port}"
        def req(path,payload=None):
            data=None if payload is None else json.dumps(payload).encode()
            return urllib.request.urlopen(urllib.request.Request(base+path,data=data,headers={"Content-Type":"application/json"}))
        try:
            self.assertEqual(json.load(req("/api/health"))["status"],"ok")
            id=json.load(req("/api/runs",{"goal":"Analyze support tickets"}))["id"]
            wait(self.engine,id,{"awaiting_approval"})
            req(f"/api/runs/{id}/decision",{"approve":True}).close()
            wait(self.engine,id,{"completed"})
            with req(f"/api/runs/{id}/report") as res:
                self.assertIn(b"Support operations briefing",res.read())
            with self.assertRaises(urllib.error.HTTPError): req("/api/runs",{"goal":""})
        finally: server.shutdown();server.server_close();t.join()

if __name__=="__main__": unittest.main()
