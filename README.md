# Relay 2.0 — Model-driven task execution and recovery

A local-first autonomous task execution portfolio project: validated plans, dependency-aware concurrent execution, bounded recovery, explicit approvals, read-only research, persisted execution traces and downloadable reports.

**Independent prototype, not a Runable product.** Built with AI assistance. The default examples use synthetic data.

**[Try the hosted interactive demo](https://relay-agent-execution-demo.affectionatelodge17.chatgpt.site)** — a separate browser-local, fixture-backed demonstration of the workflows; it does not run the Python backend or a live LLM.

## 1. Quick start (no API key)

Clone the repository:

```bash
git clone https://github.com/Bhumikamsrit/relay-autonomous-agent.git
cd relay-autonomous-agent
python -m relay.server
```

Alternatively on Windows, double-click `start.bat` in the cloned folder, or open PowerShell in that folder and run:

```powershell
python -m relay.server
```

Visit http://127.0.0.1:8000. If port 8000 is busy: `python -m relay.server --port 8001` and open http://127.0.0.1:8001. Python 3.10 or newer; no packages needed for offline mode. On macOS/Linux run `./start.sh`.

Choose **Incident recovery**. Three independent steps execute concurrently; the gateway fixture intentionally fails once with HTTP 503 and retries; the report waits for all dependencies and approval. Approve and download. All output is actual tool execution on synthetic data.

## 2. Demonstrate model recovery with no credentials

Stop the existing server, then double-click `start-recovery-demo.bat` (or `python demo_model.py`). In the UI select **Model · scripted demo (not AI)** and enter:

```text
Demonstrate recovery
```

An actual local HTTP test double returns an initial plan containing a successful calculation and an intentionally invalid division. Relay requests a replacement plan over HTTP, retains the successful output, marks the obsolete downstream report superseded and executes replacement steps referencing the preserved value. Approve the new report. The resulting calculation is 20; the report clearly labels this as scripted, not model reasoning.

This demonstration tests the protocol, failure handling and replan lifecycle, **not general LLM ability**. To test a real LLM, follow the next section.

## 3. Connect a real model (optional)

### Run with Ollama locally (free inference, no API key)

1. Install [Ollama for Windows](https://ollama.com/download/windows), then open a new PowerShell window.
2. Download a local model: `ollama pull qwen2.5:3b` (approximately 1.9 GB; a larger model may plan more reliably if your hardware supports it).
3. In your Relay repository folder, stop any existing Relay server and run `.\start-ollama.bat`. It checks for the local Ollama service and installed model, sets the local endpoint and clears any inherited model API key.
4. Open http://127.0.0.1:8000 and select **Model · Ollama local - qwen2.5:3b**. Try `Calculate 12 times 8 and prepare a Markdown report with the result.`

Alternatively, configure the model manually (also useful for the live evaluation):

```powershell
$env:RELAY_MODEL_URL = "http://127.0.0.1:11434/v1/chat/completions"
$env:RELAY_MODEL_NAME = "qwen2.5:3b"
$env:RELAY_MODEL_LABEL = "Ollama local - qwen2.5:3b"
$env:RELAY_MODEL_TIMEOUT = "120"
Remove-Item Env:RELAY_MODEL_KEY -ErrorAction SilentlyContinue
python -m relay.server
```

For another installed local model, pass its tag to the launcher, e.g. `.\start-ollama.bat qwen2.5:7b`. You can run `python evaluate_live.py` in a shell configured with the variables above to record real-model results. Model timeout is bounded to 5–180 seconds (25 seconds by default). Inference runs on your computer; the hosted browser demo remains fixture-backed. Actual Ollama inference and Windows launcher execution have not been verified in the build environment. A small model may return invalid plans; Relay rejects those instead of pretending execution succeeded.



Use a trusted model provider or local model server that implements chat-completions-style JSON requests and supports `response_format: {"type":"json_object"}`. No provider account or credential is included. The model endpoint receives the user's goal and the tool schema; recovery requests include bounded execution evidence. External page/API/report contents are retained locally and referenced by ID rather than automatically forwarded.

From the project folder in PowerShell, set the endpoint and name (replace placeholders):

```powershell
$env:RELAY_MODEL_URL = "https://YOUR-TRUSTED-PROVIDER/v1/chat/completions"
$env:RELAY_MODEL_NAME = "YOUR_MODEL"
$env:RELAY_MODEL_KEY = Read-Host "API key"
python -m relay.server
```

For a local model server use its loopback chat-completions URL, installed model name, and omit the key if not needed. You may instead run `start-model.ps1` from PowerShell (if your execution policy allows it); its key prompt is masked and removed when the server exits. Do not paste credentials into chat, the task box or GitHub. Remote usage may incur costs. For Linux/macOS export the same environment variables.

Select **Model · configured model** in the dashboard. Try:

- "Count and group support tickets by category, calculate their mean handling time, retrieve support runbooks, and prepare a Markdown report."
- "Calculate 12 times 8 and 19 plus 23, then generate a report with both values."

The adapter sends actual HTTP requests with redirect following disabled. It validates model output before execution, including nested report section shapes and literal dataset/calculator arguments; unavailable network tools are omitted from the model prompt; only known tools and prior-step references are allowed. One replacement plan is permitted after failure, and a replacement cannot reuse prior IDs or reference unsuccessful outputs. Replanning doesn't guarantee semantic goal fulfillment; inspect the resulting plan and evidence. The configured model is not given credentials or direct tool access.

## 4. Real-world read-only research and API tools

Configure **operator-trusted** destinations in PowerShell (these illustrative domains are examples, not verified live integrations):

```powershell
$env:RELAY_PAGES = '{"reference":"https://example.com/"}'
$env:RELAY_ENDPOINTS = '{"api":"https://YOUR-TRUSTED-HOST/status.json"}'
python -m relay.server
```

The dashboard lists configured aliases. In offline mode enter `research reference` to retrieve permitted HTML, extract text, headings and links, and create a briefing, or `fetch api` to retrieve JSON. The actual resolved arguments and destination are displayed at approval. Changes to the destination after approval are blocked. Reports require a separate approval. No arbitrary user URLs, logins, form submissions, purchases, shell execution or external writes are supported.

### Optional Chromium browser research

Double-click `setup-browser.bat` (requires internet and installs Playwright plus Chromium) or run:

```bash
python -m pip install playwright
python -m playwright install chromium
```

With the page alias configured, enter `browse reference`. Relay fetches the approved HTTPS HTML with a capped read and renders that snapshot in an isolated Chromium context with JavaScript disabled, network offline and routes aborted. The browser extracts visible text, headings and hyperlinks. This is a read-only browser snapshot adapter, **not a general interactive website agent**. It does not execute site scripts, navigate links, click, log in or change remote state. Dynamic sites may not expose useful content through this mechanism.

The HTTP research parser was tested with fixture HTML and the Chromium adapter was tested with a mock. Live public-site network access and actual Chromium execution were not verified in this build environment. Operator-configured endpoints must be trusted. Research rejects non-HTTPS, private DNS results and redirects, but DNS checks are defense-in-depth, not a fully isolated egress sandbox. The JSON connector also requires operator-controlled HTTPS aliases.

## Architecture

```mermaid
flowchart LR
    U[Dashboard] --> A[Local HTTP API]
    A --> E[Durable engine]
    E --> P[Offline / model planner]
    P --> V[Validate plan and references]
    V --> S[Ready-step scheduler]
    S --> T[Concurrent bounded tools]
    S --> G[Approval gate]
    G --> T
    T --> R[Retry transient failure]
    R --> T
    T --> C[Persist output and events]
    C --> S
    T --> F[Permanent failure]
    F --> M[One model recovery plan]
    M --> V
    E --> DB[(SQLite)]
    C --> D[Markdown artifact]
```

### Implementation

- Dependencies inferred from structured references such as `{"$ref":"step_id.value"}`; plans remain topologically ordered.
- Up to 3 independent non-gated steps run concurrently. Guarded steps execute individually; approval is bound to resolved arguments and configured destination.
- A transient error retries up to 3 attempts with exponential backoff. Permanent errors do not retry. In model mode a single recovery plan can replace queued steps and reference successful earlier outputs. All original steps remain in the audit trace.
- A run's history survives restart; pending approvals persist; in-flight jobs become interrupted rather than being silently replayed. A new plan may not be semantically equivalent to the old one; review outputs.
- Up to 8 steps per plan, one replan, bounded model and research response sizes. Local-only API with host/origin checks. No public deployment or multi-tenant authorization.
- Default fixture support tools: record aggregation with matched IDs and per-group averages, local runbook search, simulated provider status, arithmetic. External adapters: approved JSON GET, HTML research, optional Chromium snapshot. Report tool produces an artifact from tool results.

## API

| Method | Route | Description |
|---|---|---|
| GET | /api/health | Health |
| GET | /api/config | Planner state, alias names and available tools |
| POST | /api/runs | Create run with goal and mode |
| GET | /api/runs | Run history |
| GET | /api/runs/{id} | State, dependencies, outputs and event audit |
| POST | /api/runs/{id}/decision | Approve or reject: `{"approve":true,"step_id":"report"}` |
| GET | /api/runs/{id}/report | Markdown artifact download |

## 5. Test and evaluate

```bash
python -m unittest discover -s tests -v
python evaluate.py
```

Build-time observed result: **24/24 automated tests and 8/8 offline functional evaluations passed.** The suite covers real local HTTP model protocol exchange with a scripted response, actual concurrent execution via a three-worker barrier, validated recovery, rejection, dependency and retry logic, persistence, bounded research checks and API integration. The standalone recovery demo was also exercised via actual local HTTP through plan, failure, replan, approval and download. See `examples/sample-recovery-run.json` and the report.

Results are not production benchmarks or live-model quality claims. JavaScript syntax and DOM IDs were checked. A browser smoke script is included but a real Chromium binary was not available to execute the UI or browser research adapter here. The separate hosted browser demo was exercised; the Python-backed v2 UI has not been browser-smoke-tested in this build environment.

For an opt-in evaluation of your **configured real model**, run in the same shell after setting model variables:

```bash
python evaluate_live.py
```

Three bounded task scenarios print actual pass/fail results and elapsed time; network and report approval gates are rejected. You may incur provider charges. No live-model evaluation results were generated during this build.

Browser smoke after installing Chromium, with Relay running in another terminal:

```bash
python tests/browser_smoke.py
python -c "import runpy; runpy.run_path('tests/browser_research_smoke.py', run_name='__main__')"
```

## 6. Portfolio and deployment

This repository includes demo scripts, sample outputs, a test suite and a walkthrough in `docs/demo.md`. The hosted demo linked above is a separate browser-local implementation, not a public Python backend deployment. For a public service, replace the local server with an authenticated isolated service; add network egress controls, per-user storage, durable worker leases, rate limits, secret management, per-action idempotency, and a permission-scoped browser. Do not expose this single-user prototype directly to the internet.

**Next engineering milestone:** full browser interaction in isolated worker environments, grounded iterative goal verification, semantic retrieval, and a representative labeled real-world evaluation before claiming general autonomous performance.
