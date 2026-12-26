"""Behavioral tests for concurrency, replacement plans and bounded research."""
import json, os, threading, tempfile, time, unittest
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from relay import planner, tools, research
from relay.engine import Engine
from test_relay import wait

class V2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.engine=Engine(Path(self.tmp.name)/"test.db",retry_delay=.01)
    def tearDown(self):self.engine.close();self.tmp.cleanup()
    def test_report_section_validation_precedes_execution(self):
        with self.assertRaisesRegex(tools.ToolError,"Every report section"):
            planner.check([planner.step("r","Report","write_report",{"title":"Report","sections":[{"title":"Wrong heading","content":"data"}]})])
        with self.assertRaisesRegex(tools.ToolError,"Report sections"):
            planner.check([planner.step("r","Report","write_report",{"title":"Report","sections":{"heading":"x","content":"y"}})])
    def test_grouped_averages_and_matching_ids(self):
        data=tools.execute("analyze_records",{"dataset":"tickets","group_by":"category","average":"minutes"},1)
        self.assertEqual(data["group_averages"],{"Payments":37.5,"Settlements":20,"Refunds":28})
        self.assertEqual(data["average"]["value"],30.75)
        urgent=tools.execute("analyze_records",{"dataset":"tickets","filter":{"status":"open","priority":"P1"}},1)
        self.assertEqual(urgent["record_ids"],["T-101","T-105"])
        report=tools.execute("write_report",{"title":"Ticket analysis","sections":[{"heading":"Category averages","content":data},{"heading":"P1","content":urgent}]},1)
        self.assertIn("| Payments | 4 | 37.5 |",report["markdown"])
        self.assertIn("T-101, T-105",report["markdown"])
    def test_invalid_static_tool_arguments_rejected(self):
        with self.assertRaisesRegex(tools.ToolError,"Dataset must"):
            planner.check([planner.step("a","Bad","analyze_records",{"dataset":"support_tickets"})])
        with self.assertRaisesRegex(tools.ToolError,"Operands must"):
            planner.check([planner.step("a","Bad","calculate",{"operation":"divide","a":"tickets","b":2})])
    def test_model_timeout_is_bounded(self):
        with patch.dict(os.environ,{"RELAY_MODEL_TIMEOUT":"120"}):
            self.assertEqual(planner.model_timeout(),120)
        for invalid in ("0","181","unbounded"):
            with patch.dict(os.environ,{"RELAY_MODEL_TIMEOUT":invalid}):
                with self.assertRaises(ValueError):planner.model_timeout()
    def test_parallelism_is_real(self):
        barrier=threading.Barrier(3,timeout=2)
        original=tools.execute
        def wrapped(tool,args,attempt,**kw):
            if attempt==1 and tool!="write_report":barrier.wait()
            return original(tool,args,attempt,**kw)
        with patch("relay.engine.tools.execute",side_effect=wrapped):
            id=self.engine.start("Investigate gateway incident")
            r=wait(self.engine,id,{"awaiting_approval","failed"})
            self.assertEqual(r["status"],"awaiting_approval")
            self.assertTrue(any(e["kind"]=="parallel" for e in r["events"]))
            self.engine.decide(id,True,"report");wait(self.engine,id,{"completed"})
    def test_real_local_model_transport_and_replan(self):
        requests=[]
        initial=[planner.step("good","Compute base","calculate",{"operation":"add","a":2,"b":3}),planner.step("bad","Invalid division","calculate",{"operation":"divide","a":1,"b":0}),planner.step("old","Old report","write_report",{"title":"Old","sections":[{"heading":"Bad","content":planner.ref("bad")} ]})]
        updated=[planner.step("fix","Compute replacement","calculate",{"operation":"multiply","a":planner.ref("good.value"),"b":4}),planner.step("newreport","New report","write_report",{"title":"Recovery","sections":[{"heading":"Result","content":planner.ref("fix")} ]})]
        class MockModel(BaseHTTPRequestHandler):
            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                body=json.dumps({"choices":[{"message":{"content":json.dumps({"steps":initial if len(requests)==1 else updated})}}]}).encode()
                self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
        server=ThreadingHTTPServer(("127.0.0.1",0),MockModel);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with patch.dict(os.environ,{"RELAY_MODEL_URL":f"http://127.0.0.1:{server.server_port}/chat","RELAY_MODEL_NAME":"mock"}):
                id=self.engine.start("Compute and recover","model")
                r=wait(self.engine,id,{"awaiting_approval","failed"})
                self.assertEqual(r["status"],"awaiting_approval");self.assertEqual(r["replans"],1)
                self.assertEqual(len(requests),2)
                self.assertIn("good",requests[1]["messages"][1]["content"])
                self.assertEqual(next(s for s in r["steps"] if s["id"]=="old")["status"],"superseded")
                self.assertEqual(next(s for s in r["steps"] if s["id"]=="fix")["output"]["value"],20)
                self.engine.decide(id,True,"newreport");wait(self.engine,id,{"completed"})
        finally:server.shutdown();server.server_close();thread.join()
    def test_replan_bounded(self):
        bad=lambda id: [planner.step(id,"Invalid","calculate",{"operation":"divide","a":1,"b":0})]
        with patch("relay.engine.planner.plan",side_effect=[bad("x"),bad("y")]) as p:
            id=self.engine.start("Recover","model");r=wait(self.engine,id,{"failed"})
            self.assertEqual(p.call_count,2);self.assertEqual(r["replans"],1)
    def test_replan_cannot_reference_failed_or_reuse_ids(self):
        with self.assertRaises(ValueError):planner.check([planner.step("x","Duplicate","calculate",{"operation":"add","a":1,"b":2})],prior=["x"])
        with self.assertRaises(ValueError):planner.check([planner.step("new","Bad ref","calculate",{"operation":"add","a":planner.ref("failed.value"),"b":2})],prior=["good"],reserved=["failed"])
    def test_read_page_approval_and_exact_destination(self):
        with patch.dict(os.environ,{"RELAY_PAGES":'{"docs":"https://example.com/docs"}'}),patch("relay.research.fetch",return_value="<h1>Reference</h1><p>Verified content</p><script>ignore me</script><a href='/more'>More</a>") as fetch:
            id=self.engine.start("research docs")
            r=wait(self.engine,id,{"awaiting_approval"})
            self.assertEqual(r["steps"][0]["approval_destination"],"https://example.com/docs");fetch.assert_not_called()
            with self.assertRaises(ValueError):self.engine.decide(id,True,"wrong")
            self.engine.decide(id,True,"page")
            r=wait(self.engine,id,{"awaiting_approval","failed"})
            self.assertEqual(r["steps"][0]["output"]["headings"],["Reference"])
            self.assertNotIn("ignore me",r["steps"][0]["output"]["text"])
            self.assertEqual(r["steps"][0]["output"]["links"],["https://example.com/more"])
            self.engine.decide(id,True,"report");wait(self.engine,id,{"completed"})
    def test_changed_destination_is_blocked(self):
        with patch.dict(os.environ,{"RELAY_PAGES":'{"docs":"https://example.com/docs"}'}),patch("relay.research.fetch") as fetch:
            id=self.engine.start("research docs");wait(self.engine,id,{"awaiting_approval"})
            os.environ["RELAY_PAGES"]='{"docs":"https://example.org/other"}'
            self.engine.decide(id,True,"page");r=wait(self.engine,id,{"failed"})
            self.assertIn("changed since approval",r["error"]);fetch.assert_not_called()
    def test_browser_adapter_routes_snapshot(self):
        with patch.dict(os.environ,{"RELAY_PAGES":'{"docs":"https://example.com/docs"}'}),patch("relay.research.fetch",return_value="<p>example</p>"),patch("relay.research.browser_extract",return_value={"url":"https://example.com/docs","text":"example","method":"mocked browser"}) as browser:
            id=self.engine.start("browse docs");wait(self.engine,id,{"awaiting_approval"});self.engine.decide(id,True,"page")
            r=wait(self.engine,id,{"awaiting_approval","failed"});self.assertEqual(r["steps"][0]["output"]["method"],"mocked browser");browser.assert_called_once()
    def test_private_dns_and_non_https_blocked(self):
        with patch("socket.getaddrinfo",return_value=[(2,1,6,"",("127.0.0.1",443))]):
            with self.assertRaises(tools.ToolError):research.fetch("https://example.com")
        with patch.dict(os.environ,{"RELAY_PAGES":'{"bad":"http://127.0.0.1/"}'}):
            with self.assertRaises(tools.ToolError):research.destination("bad")

if __name__=="__main__":unittest.main()
