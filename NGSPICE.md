# Electrical simulation in Design Studio

Open an approved conversation revision and click **Run Simulation**. Simulation history, settings, model information, verification results and logs are available on the Simulation page. Select a previous revision in the header to open its own history. The Reports page offers the same measured traces, requirement comparisons, JSON downloads and browser Print / Save PDF.

## Installation

Run the backend from the `backend` directory. The following examples assume a fresh checkout. Keep an existing `.env` when updating an installation.

**Windows PowerShell**

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -c constraints.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe setup_windows_models.py
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

The existing Windows installer installs pinned x64 Ngspice and SKY130A packages under the user's application-data directory. Skip that installation step when a working executable is already installed. A full executable path in `NGSPICE_PATH` can contain spaces. Both Windows executable names are supported.

**Linux (Debian or Ubuntu)**

```sh
sudo apt-get update
sudo apt-get install ngspice python3-venv
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -c constraints.txt
test -f .env || cp .env.example .env
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m uvicorn app.main:app --port 8000
```

In a second terminal, run `npm ci` and `npm run dev` from `frontend`. Configure `VITE_API_BASE_URL` to match the API, including its `/api` prefix. The default is `http://127.0.0.1:8000/api`.

**Backend environment**

```dotenv
NGSPICE_PATH=ngspice
NGSPICE_TIMEOUT_SECONDS=120
SIMULATION_OUTPUT_DIR=./simulation_runs
PDK_ROOT=
PDK_NAME=sky130A
PDK_MODEL_PATH=libs.tech/ngspice/sky130.lib.spice
```

PATH discovery also checks `ngspice_con`. The backend retains support for `NGSPICE_BIN` and the existing Windows installer location. A manually configured `NGSPICE_PATH` takes precedence. For Linux SKY130A, point `PDK_ROOT` at an installed open_pdks tree containing `sky130A/libs.tech/ngspice/sky130.lib.spice` and `sky130A/libs.ref/sky130_fd_pr/spice`. Alternatively point `SKY130A_PATH` directly at the sky130A directory. Generic revisions work without a PDK. Check `GET /api/health` for the result of executing the version command.

## Architecture and persistence

`PDK_ROOT` contains the directory named by `PDK_NAME`. The existing `SKY130A_PATH` setting can point directly to a SKY130A installation. `PDK_MODEL_PATH` accepts a file inside that installation, either absolute or relative to its directory. A missing configured file blocks process simulation. Health checks file and directory presence. The separate smoke test executes the installed NMOS model at 27 °C, holds the drain at 1.8 V, and sweeps the gate from 0 to 1.8 V in 0.1 V steps. The workflow checks the design's device definitions, geometry and operating point for each requested process corner.

From PowerShell, run `Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/pdk/smoke-test`. Each successful test returns 19 measured points. Inspect `status` and `error` if the test fails. New SKY130A design decks reference the resolved library path and selected corner. Previously saved revisions with the older library-name placeholder remain readable. The simulation parser accepts both native binary and ASCII raw plots from Ngspice.

The FastAPI backend has two design representations. The six-agent workflow stores a legacy schematic document on a design. The conversation workflow stores the finalized specification, device graph, canonical exported netlist and approval together in a numbered `conversation_runs` revision. Design Studio renders the latter. Previously its run button posted to the former, expected a different response structure, and could select a design from session storage. The old runner used temporary decks and parsed scalar stdout. The existing Reports page showed structural and PDK checks.

Studio now sends the selected revision ID. A bounded in-process worker reads its approved graph and compares the rendered device netlist with the stored netlist. The compiler accepts supported device, source, model and analysis syntax and builds a separate testbench. Executing user-supplied control scripts and specifying arbitrary library paths are outside the API. Generic MOS simulations use the revision's explicit N/P definitions or the graph renderer's documented Level 1 defaults. The defaults use VTO ±0.42 V, KP 200/100 µA/V² for NMOS/PMOS and LAMBDA 0.04/V. PDK simulations use the installed SKY130A library and its subcircuit terminal and geometry conventions.

Each simulation has its own UUID directory. Each analysis retains `circuit.cir`, `simulation.log`, stdout, stderr, native binary raw output and full-resolution numerical CSV. The directory also contains `approved.cir` and a chart preview. All metrics use full-resolution data. AC CSV values preserve complex numbers. Execution uses an argument list with `-n -b -o simulation.log -r simulation.raw circuit.cir`. The runner checks numerical data and plot types, enforces time and output bounds, and terminates the child on cancellation. Linux also applies process limits where supported.

**Database migration:** Use the existing Alembic head. No new table, column, or migration is required. Each simulation uses an `agent_runs` row with its revision ID, settings, artifact directory, timestamps, state, errors, Ngspice version, per-deck SHA-256 hash, electrical metrics and verification outcomes. Progress and Copilot discussion append to `conversation_events`. Keep the database and artifact directory together in backups. Restoring absolute artifact paths requires preserving the directory location. Run one API worker per database for this in-process queue. On restart unfinished runs are marked failed and may be rerun.

## Backend API

Interactive schemas are available at `/docs`. All paths below have the `/api` prefix.

| Method and path                                                 | Result                                                                       |
| --------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| GET /health | Application and Ngspice health plus PDK name, technology, resolved model path, file presence and installation availability |
| POST /pdk/smoke-test?corner=tt | Execute the SKY130A NMOS DC sweep and return the selected library, corner and measured gate voltages and drain currents |
| GET /designs/{id}/simulation-revisions                          | Approved revisions for the circuit                                           |
| POST /revisions/{revision_id}/simulations                       | HTTP 202 with a queued UUID                                                  |
| GET /revisions/{revision_id}/simulations                        | Newest-first revision history                                                |
| GET /designs/{id}/simulations                                   | Simulations across this circuit's revisions                                  |
| GET /simulations/{id} or /simulations/{id}/status               | Lifecycle state, progress events and recorded evidence                       |
| GET /simulations/{id}/results or /simulations/{id}/report       | Specification, conditions, metrics, checks, waveform previews and conclusion |
| GET /simulations/{id}/logs                                      | Tail of each engine log, stdout and stderr                                   |
| GET /simulations/{id}/artifacts/{analysis_directory}/{filename} | Executed deck, full engine log, binary raw data or CSV                       |
| POST /simulations/{id}/cancel                                   | Cancel a queued or active run                                                |
| GET or POST /simulations/{id}/discussion                        | Retrieve discussion or submit a JSON question for the configured Copilot     |
| POST /simulations/{id}/optimize                                 | Approve a proposed revision experiment, with max_iterations from 1 to 5      |

Send `{}` to run the circuit-specific plan. Example rerun body:

```json
{"analyses":["tran"],"temperature_C":27,"step_s":5e-12,"stop_s":1e-8,"startup_s":2e-9}
```

Analyses are `op`, `dc`, `ac`, `tran` and `noise`. Transient overrides include `start_s` and `max_step_s`. AC supports `start_Hz`, `stop_Hz`, `sweep` (dec/oct/lin) and `points_per_decade` (total count for lin). Supply `corner` for a PDK revision. Model mode follows the approved revision. Temperature and corner lists in the UI create independently addressable runs for each condition. Failed runs expose diagnostic text and any artifacts produced before failure. Legacy design APIs retain their original response shapes.

## Measurement and review

- **Ring oscillator.** Validate the stage-by-stage feedback and bulk mapping. Plot stage voltages, interpolate rising n1 crossings, and average complete post-startup periods. Frequency requires multiple consistent cycles and sustained transitions. Stage delay is period / (2 × stages). The service can extend the default window once by 4× under the run limits. An explicit stop time stays fixed.
- **RC filter.** Measure passband and interpolate the half-power crossing in log-frequency space. Compare against 1/(2πRC). Optional transient excitation measures the unit-step response.
- **Two-stage op-amp.** The supported unity-feedback topology accepts a zero-DC series AC source at the feedback gate. The return ratio uses −V(out)/V(feedback gate). The independent transient step measures slew and 2% settling. A DC input sweep measures the output range for that load and sweep. The operating point includes available generic MOS device vectors.
- **Differential CTLE.** AC response divides differential output by differential input. Measurements include low- and high-frequency gain, peaking above low-frequency gain, peak frequency and upper half-power bandwidth relative to the peak. Transient and noise fixtures are also available.
- **Verification.** Each comparison uses unrounded simulation values. A completed run can have failed targets. Unsupported requested checks are recorded as unmeasured or inapplicable. A report with no applicable targets records NO_TARGET. Free-form specifications depend on the existing requirements extractor.
- **Optimization.** Supported proposals adjust RC resistance for cutoff, oscillator loading for frequency, or Miller capacitance for phase margin. Approval starts a new workflow revision, revalidates, reruns under the same conditions and records before/after metrics. A higher iteration allowance explicitly authorizes bounded additional experiments. A failed simulation, unavailable proposal, satisfied target or iteration limit ends the sequence.

## Acceptance evidence

On the configured Windows installation, Ngspice 47 returned 19 measured points for the SKY130A TT NMOS smoke test. At 27 °C and 1.8 V drain bias, drain current increased from 1.93235 pA at zero gate voltage to 225.514 µA at 1.8 V gate voltage. An isolated five-stage ring revision passed the device compatibility stage, exported its configured TT library, and completed transient analysis. Four full periods gave 130.701 MHz and 765.104 ps per stage. The report marked its 400–500 MHz frequency target FAIL.

The approved five-stage oscillator revision `9de6ea58-be46-43d4-9970-bbcbf8a223a1` ran in generic mode at 27 °C. Run `d4a91065-6578-41b8-8ce9-6ecf9f28c9b1` is available in this workspace's simulation history. The backend captured 2,011 points and all five stage voltages. Three complete post-startup periods gave 460.339460 MHz and 217.230997 ps per stage. Minimum and maximum n1 were 0.000291666 V and 1.799708 V. All four engineer-specified IC04 checks passed.

The 1 kΩ / 100 nF acceptance run used the canonical 50-point-per-decade sweep. Measured cutoff was 1,591.412444 Hz versus 1,591.549431 Hz theoretical, an error of −0.00861%. The previously tested 80-point override gave 1,591.468876 Hz. Both satisfy the requested 1% acceptance bound.

The generic op-amp fixture measured 96.7387 dB low-frequency gain, 32.0515 MHz unity-gain bandwidth, 62.4664° phase margin and 16.5 ns settling. Its 90 dB minimum gain check passed and its 70° minimum phase-margin check failed. The CTLE peaked at 354.813 MHz, 3.6285 dB above its low-frequency response. A separate test loaded the installed SKY130A SS library at 60 °C and verified a transient output swing on n1.

Reproduce with `python -m pytest -q tests/test_revision_ngspice.py` from the backend environment. The browser acceptance test is `npm test -- tests/ngspice.spec.js` from the frontend. It creates an approved revision, starts Ngspice, reopens the run after refresh and downloads a verification report.

## Scope and limitations

These are pre-layout electrical results. Foundry manufacturing sign-off, layout, DRC, LVS and extracted-parasitic analysis remain outside these reports. The compiler supports the repository's circuit templates. Arbitrary imported subcircuits, arbitrary netlist statements and unconstrained LLM-driven optimization require additional adapters. SKY130A uses process MOS models with ideal passive loads. AC loop-gain measurement is specific to the supported high-impedance feedback gate. Step slew depends on stimulus amplitude. The waveform viewer uses sampled previews and its local CSV button exports displayed traces. Use the per-analysis CSV for full resolution. PDF export uses the browser's print dialog.

Windows Ngspice 47 passed the full backend suite (81 tests, four warnings). A Debian container with Python 3.13, Ngspice 44.2 and the SKY130A tree mounted read-only passed all 14 electrical integration tests, including timeout handling and the SS corner at 60 °C. The frontend production build passed. The full Playwright run had five passes and two failures, and the dedicated simulation browser test passed again independently. The two existing assistant browser tests involving **Start Local Demo** and the mobile **Project name** input timed out before the simulation workflow.

## Files

New backend modules are `backend/app/services/revision_testbench.py`, `revision_simulation.py`, and `electrical_measurements.py`. Existing backend changes are in `app/api/routes/{health,simulation}.py`, `app/core/config.py`, `app/main.py`, `app/services/{compatibility,optimization_engine,specification,spice_parser,spice_runner}.py`, and `backend/.env.example`. The acceptance suite is `backend/tests/test_revision_ngspice.py`.

New frontend modules are `frontend/src/features/simulation/{RunResults.jsx,useSimulation.js}`. Updates connect `SimulationPage.jsx`, `reports/ReportsPage.jsx`, `design-studio/{DesignStudio,StudioCopilot,StudioWorkspace}.jsx`, `shared/WaveformViewer.jsx` and `frontend/src/api.js`. The browser test is `frontend/tests/ngspice.spec.js`. README.md links to this guide. The root ignore file excludes simulation artifacts from version control.

## Captured Ngspice logs

RC acceptance run, AC analysis.

```text
Note: vin: has no value, DC 0 assumed

Note: No compatibility mode selected!


Circuit: circuit lab proposal

binary raw file "simulation.raw"
Doing analysis at TEMP = 27.000000 and TNOM = 27.000000

Using SPARSE 1.3 as Direct Linear Solver
No. of Data Columns : 4

No. of Data Rows : 601

Total analysis time (seconds) = 0.000999928

Total elapsed time (seconds) = 0.007

Total DRAM available = 16221.254 MB.
DRAM currently available = 3048.715 MB.
Maximum ngspice program size =    9.379 MB.
Current ngspice program size =    9.379 MB.

```

Approved oscillator revision, transient analysis.

```text

Note: No compatibility mode selected!


Circuit: circuit lab proposal

binary raw file "simulation.raw"
Doing analysis at TEMP = 27.000000 and TNOM = 27.000000

Using SPARSE 1.3 as Direct Linear Solver
No. of Data Columns : 8
Operating point simulation skipped by 'uic',
  now using transient initial conditions.

No. of Data Rows : 2011

Total analysis time (seconds) = 0.00999999

Total elapsed time (seconds) = 0.013

Total DRAM available = 16221.254 MB.
DRAM currently available = 3283.590 MB.
Maximum ngspice program size =    9.434 MB.
Current ngspice program size =    9.434 MB.

```
