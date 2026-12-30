# Circuit Lab workflow guide and implementation report

## Windows CMD quick start

Use two CMD windows from the repository root. These commands assume the checkout location on the development machine. Change the first line on another machine. The tested environment used Python 3.14.10, Node 26.14.0 and Windows x64. The backend constraints file pins the tested direct dependencies. It is optional on platforms requiring other compatible versions.

### API

~~~
cd /d "%USERPROFILE%\Documents\CircuitLab\backend"
if not exist .venv\Scripts\python.exe py -3.14 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt -c constraints.txt
if not exist .env copy .env.example .env
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m alembic check
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
~~~

### Browser app

~~~
cd /d "%USERPROFILE%\Documents\CircuitLab\frontend"
npm ci
npm run dev
~~~

Open [chat](http://127.0.0.1:5176/chat.html) or [diagnostics](http://127.0.0.1:8000/api/diagnostics). Click the connection indicator for the frontend version and configuration summary. Stop Vite before a clean install on Windows because it locks native modules. The existing Start-Circuit-Lab.cmd runs Vite only.

### SKY130A and ngspice

The current machine already has both under %LOCALAPPDATA%\CircuitLab. On a new Windows x64 installation with curl.exe and a tar.exe supporting Zstandard, run the following before starting the API.

~~~
cd /d "%USERPROFILE%\Documents\CircuitLab\backend"
.venv\Scripts\python.exe setup_windows_models.py
"%LOCALAPPDATA%\CircuitLab\tools\ucrt64\bin\ngspice_con.exe" -v
~~~

The installer downloads checksum-pinned archives from [Volare](https://github.com/chipfoundry/volare/releases/tag/sky130-fa87f8f4bbcc7255b6f0c0fb506960f531ae2392) and [MSYS2 UCRT64](https://repo.msys2.org/mingw/ucrt64/). It installs only simulation models and a private copy of ngspice 47 with optional MSYS2 XSPICE startup loads disabled. It leaves system PATH and .env untouched and refuses to overwrite installed directories. Use --destination D:\CircuitModels for a different location, then use the two paths it prints. Be aware older MSYS2 releases may eventually leave the mirror.

To use an existing installation, add these settings to backend/.env with your actual paths or set them in the API CMD window before starting Uvicorn.

~~~
set "SKY130A_PATH=%LOCALAPPDATA%\CircuitLab\sky130A"
set "NGSPICE_BIN=%LOCALAPPDATA%\CircuitLab\tools\ucrt64\bin\ngspice_con.exe"
set "SPICE_TIMEOUT_S=60"
~~~

SKY130A_PATH points at the directory containing libs.tech/ngspice/sky130.lib.spice and libs.ref/sky130_fd_pr/spice. Alternatively set PDK_ROOT to its parent. NGSPICE_BIN takes priority over PATH and the per-user install. The timeout applies per corner. Restart the API and select Retry Validation. Paths and executables are controlled by the operator. The browser cannot change server paths. The standalone exported deck uses a portable library filename. Replace it in the .lib directive with the quoted absolute path to sky130.lib.spice before executing outside Circuit Lab.

On Linux or WSL, run the backend, Python venv and ngspice in the same Linux environment. Install ngspice through the distribution package manager and use a matching open_pdks tree with the same two directories. Use Linux paths and .venv/bin/python. WSL is optional on Windows. The Windows installer does not install layout tools.

### Configuration

Use backend/.env.example for defaults. DATABASE_URL defaults to sqlite:///./circuit_lab.db relative to the backend working directory. CORS_ORIGINS is a JSON array of frontend origins. API_PREFIX defaults to /api. VITE_API_BASE_URL is a frontend build-time variable including /api. LLM_PROVIDER, LLM_MODEL, LLM_BASE_URL and optional GROQ_API_KEY or LLM_API_KEY enable external technical answers. Technical questions may send the current specification to that provider. No key is required for the deterministic design pipeline. The diagnostics flag means credentials are configured. It does not test remote access. Do not commit .env.

## What changed and why

| Symptom | Cause and change |
| --- | --- |
| Stopped after retrieval, stale tracker, unclear pauses | The original chat assistant returned immediately after extraction and IP lookup. Its review component separately inferred progress and required manual compatibility and approval calls. The new coordinator checkpoints actual operations, results and available actions. |
| Lost cards and repeated questions | Browser messages contained only text. One shared brief, architecture and match set was replaced on each update. The backend now stores message snapshots alongside immutable revision outputs. Follow-ups merge typed values against the latest specification. |
| Wrong intent and different machines | The former narrow update pattern defaulted to new design. Local parsing, mutable browser projects, differing database content, optional LLM calls, variable dependency versions and offline fallback could produce different candidates. Connected chat uses backend rules, stable ID tie-breaking, explicit reference selection and the same versioned JSON catalog. No embedding or vector service was found. |
| Generic model treated as process evidence | Old metadata checks used example or entered voltage limits. The new adapter inspects actual definitions, bins, terminal order and connections and invokes ngspice with generated inputs. |
| Limited schematic coverage | The original browser studio selected op-amp or CTLE demos. Approved revisions use a separate Studio view with a named-net schematic and a SPICE deck generated from the same graph. |

### Code and data

- backend/app/models/conversation.py, models/__init__.py and alembic/versions/7e2c4627498a_conversation_runs.py add conversation_runs and conversation_events. The migration uses the existing design ID as the conversation ID. It creates tables and indexes without rewriting existing records. Each run has a unique conversation and revision pair. Stage JSON includes timings, source inputs, dependencies, output graphs, checks and approval state. Events contain the ordered, separate message snapshots. Duplicate submissions use the same request_id scoped to the conversation.
- backend/app/services/workflow_manager.py and app/api/routes/conversations.py implement the four stages, technical questions, recovery, status, SSE and diagnostics. app/main.py registers the router and startup recovery. The older chat and six-agent APIs remain available to existing consumers. Their independent records do not drive the new chat.
- backend/app/services/specification.py normalizes units, records original values and provenance, screens mandatory parameters and ranks compatible catalog entries and previously verified, approved legacy designs. A PDK-only change reuses the previous research snapshot. Supply changes rerank. New circuit types start with a fresh specification. Every revision preserves the original chat cards. A retrieval score is not verification evidence.
- backend/app/services/circuit_graph.py and compatibility.py cover the ideal RC low-pass network, odd inverter rings, simple and cascode current mirrors, differential amplifier, two-stage op-amp, differential CTLE and comparator. Device IDs and named pins define electrical connectivity. Ideal passives remain labeled. The SKY130A adapter checks 01v8 NMOS and PMOS subcircuits, reads model bins, checks rail span against [SkyWater device documentation](https://skywater-pdk.readthedocs.io/en/main/rules/device-details.html), converts metre dimensions to open_pdks micrometre arguments and checks BSIM4 operating-point elaboration. It has no layout or sign-off capability. Explicit generic mode is visibly unverified. Unsupported PDKs pause. Physical passive mapping is unavailable.
- backend/app/core/config.py, .env.example, constraints.txt and setup_windows_models.py cover configuration and reproducible setup. No runtime library additions were necessary.
- frontend/src/Assistant.jsx, WorkflowCards.jsx, assistant.css, api.js and main.jsx handle history, project selection, connection status, progress, versioned artifacts and Studio. Previous browser-only chats remain readable on their original origin. Their former mutable reviews cannot be reconstructed beyond what was actually saved. Local demo drafts stay in that browser. Connected messages reload from the server. An approved URL contains its run ID and opens the saved revision.
- backend/tests/test_conversations.py and frontend/tests/assistant.spec.js cover the new contract. README.md and backend/README.md link here.

### API and recovery

The [API explorer](http://127.0.0.1:8000/docs) documents the endpoints. Create a project with POST /api/projects and a design with POST /api/projects/{project_id}/designs. Use GET /api/conversations to find chats. POST /api/conversations/{design_id}/messages accepts a JSON object with text and a client-generated request_id. Reuse that ID for transport retries. GET on the same URL restores messages and current run. GET /api/workflows/{run_id} returns an individual revision. GET /api/workflows/{run_id}/events accepts Last-Event-ID or after for replay. Live events trigger snapshot refreshes. Polling covers lost streams and cursor comparisons discard older responses.

POST /api/workflows/{run_id}/{action} accepts retry, resume, cancel, generic or approve. PDK validation runs within a revision and retry rechecks it. GET /api/pdk/status reports installation availability. Approval is separate from four-stage completion. Process interruption can replay the unfinished stage, including an external probe. Completed stages remain checkpointed. Only a single API process should coordinate a given database. Threads handle long work while the in-process lock serializes short writes.

## Shared development and second-machine check

Run one API instance behind a trusted private, authenticated HTTPS proxy. Keep SQLite on that host. Back up its database before deployments. Preserve SSE without proxy buffering. Restrict access to trusted collaborators because this application has no per-user access control. Configure CORS_ORIGINS for each exact frontend origin. In each frontend CMD window run the following with your server name.

~~~
set "VITE_API_BASE_URL=https://lab.example.org/api"
npm run dev
~~~

For independent installations, compare Git revision and uncommitted changes, Python constraints, npm lockfile, schema, catalog fingerprint, available verified designs, ngspice version and PDK revision. Start a new chat on each machine. Enter “Design a five-stage CMOS ring oscillator using IC04.” Then enter “Use SKY130A.” Compare the normalized specification, selected ID, status sequence, device connections and exported deck. Ignore timestamps and identifiers. Compare generic results only with explicit generic runs. Remote LLM text can vary.

## Verification

Run these from the project root in CMD. The browser suite creates a disposable API on port 18017 and uses port 5189 for Vite.

~~~
cd backend
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m alembic check
cd ..\frontend
npx playwright install chromium
npm run build
set "TEST_BUILD=1"
npm test
~~~

| Check | Observed result on development Windows machine |
| --- | --- |
| Clean npm ci with Vite already running | FAIL on a locked native binding. npm install --no-audit --no-fund succeeded without a lockfile change. PASS on a subsequent clean npm ci --no-audit --no-fund in an isolated directory. |
| Backend and migrations | PASS. 64 pytest tests, four warnings from existing serialization and dependency deprecations. Clean database upgrade, existing database upgrade and schema comparison passed. |
| Frontend build and Chromium | PASS. Six tests on a production build, including mobile approval, restoration during execution, disconnected backend, reconnection, explicit demo and existing editor and agent flows. The mobile approval test checks console errors. The disconnection test deliberately aborts network calls. |
| Workflow and recovery | PASS. Includes repeated keys, rapid revisions, cancellation by supersession, SSE replay, changed supply, preserved cards, project isolation and a separate process exiting during Stage 3 and recovering on startup. |
| PDK and SPICE | PASS. Missing and Level 1-only libraries were blocked. An out-of-bin fixed width was rejected. Nine decks produced ngspice data, including the real SKY130A ring transient. No target frequency, natural startup, gain, yield or other performance qualification was asserted. A clean separate Windows model install passed the SKY130A check. |
| Multiple physical machines, shared hosted deployment, WSL, live provider, exhaustive PVT, DRC and LVS | NOT RUN. Repeatability was checked with clean project states on one machine. |

### Limits

Extraction and synthesis are template-based. Unsupported language or combinations of constraints can require manual review. Check all values, assumptions and test fixtures before approval. The diagram uses repeated named nets instead of routed wires. The approved Studio view provides review, a testbench deck and export. The legacy interactive demo editor is separate. The real simulator check is an operating point, while the deck execution tests run separately and do not populate project performance results. Tests do not cover every possible design, process corner or fixed topology. The installed kit covers simulation only.
