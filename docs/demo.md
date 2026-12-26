# 90-second Relay demo

1. Launch Relay 2.0 in offline mode. Show incident analysis: 3 independent tools execute in parallel, one simulated 503 retries successfully, and the report waits for dependencies and approval. Download the report.
2. Stop the server, launch the scripted recovery demo and choose its explicitly labeled mock-model mode. Run "Demonstrate recovery." Show the failed step, preserved successful result, replacement plan, superseded old report and approval. The scripted model endpoint is a test double.
3. If you have configured a real model and verified it yourself, show a separate real-model run. If not, explain the live integration is optional and unverified.
4. Show actual 21 automated tests, 8 fixture evaluation cases, and the example recovery trace. Explain no external browser actions or production benchmarks are claimed.

## Design discussion

- Why dependency-aware execution rather than linear scheduling?
- How can an approval be made stale? Explain binding destination and resolved arguments.
- Why preserve successful outputs on replan? How to avoid duplicate side effects?
- How would you isolate untrusted content and browser actors in production?
- How would you measure plan validity, end-to-end success, recovery rate, costs, latency and human intervention on representative tasks?
