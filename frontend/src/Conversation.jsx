import { useState, useRef, useEffect } from "react";
import { Header, Icon } from "./ui";
import WorkflowDashboard from "./WorkflowDashboard";
import {
  ensureBackendDesign,
  analyzeRequirements,
  getRequirements,
  updateRequirements,
  approveRequirements,
  generateArchitecture,
  getArchitecture,
  updateArchitecture,
  approveArchitecture,
  generateSchematic,
  getSchematic,
  updateSchematic,
  approveSchematic,
  getNetlist,
  generateSizing,
  getSizing,
  optimizeSizing,
  applySizing,
  rejectSizing,
  runSimulation,
  getSimulation,
  runVerification,
  getVerification,
} from "./api";
import {
  projects,
  seed,
  parseDesign,
  compose,
  clearThread,
  isEqualizer,
  ctleExample,
  eqAnswer,
  readEQ,
  eqSummary,
} from "./design";
const example =
  "Design a two-stage op-amp with a 1.8 V supply, 2 pF load, 60 dB gain, 10 MHz bandwidth, 60° phase margin and 1 mW maximum power.";

function analyze(thread) {
  const values = {
    spec: Array(6).fill(null),
    sizes: Array(7).fill(null),
    cc: null,
    length: null,
  };
  const names = [
    "Supply",
    "Load CL",
    "DC gain",
    "Bandwidth",
    "Phase margin",
    "Power limit",
    "Cc",
    "Channel length",
    ...seed().sizes.map((_, j) => "M" + (j + 1)),
  ];
  const suffix = [
    "V",
    "pF",
    "dB",
    "MHz",
    "°",
    "mW",
    "pF",
    ...Array(8).fill("µm"),
  ];
  const flat = (d) => [...d.spec, d.cc, d.length, ...d.sizes];
  const fmt = (v, j) => names[j] + " " + v + " " + suffix[j];

  const messages = [];
  let transcript = "";
  for (const msg of thread) {
    if (isEqualizer(msg) && /gpdk/i.test(msg)) transcript = "";
    transcript += msg + "\n";
    if (isEqualizer(transcript)) {
      messages.push(eqAnswer(transcript));
      continue;
    }
    const parsed = parseDesign(msg),
      changes = flat(parsed)
        .map((v, j) => (v ? fmt(v, j) : ""))
        .filter(Boolean);
    for (const k of ["spec", "sizes"])
      values[k] = values[k].map((v, j) => parsed[k][j] ?? v);
    for (const k of ["cc", "length"]) if (parsed[k]) values[k] = parsed[k];
    const next = values.spec.findIndex((v) => !v);
    const hint = [
      "What supply voltage should I use? Try “1.8 V”.",
      "What load should I use? Try “CL = 2 pF”.",
      "What gain do you need in dB?",
      "What unity-gain bandwidth do you need in MHz?",
      "What phase margin do you need in degrees?",
      "What power limit do you need in mW?",
    ][next];
    let answer = changes.length
      ? "Updated " +
        changes.join(" · ") +
        ".\n" +
        (hint ||
          "All six targets are set. Add transistor widths or a Miller capacitor value, or review the full prompt.")
      : /^\s*(hi|hello|hey)\b/i.test(msg)
        ? "Hello! I'm Circuit Lab. What analog circuit would you like to design or work on today?"
        : "I can help you design an analog circuit, extract requirements, or search reusable IP. Try describing your circuit (e.g., 'Design a differential CTLE in gpdk045') or specifying a target like 'gain 65 dB'.";
    if (!changes.length && /summary|summari|targets|values/i.test(msg))
      answer =
        flat(values)
          .map((v, j) => (v ? fmt(v, j) : ""))
          .filter(Boolean)
          .join(" · ") ||
        "No values yet. Start with a supply voltage or a gain target.";
    messages.push(answer);
  }

  return { messages, values, transcript };
}
export function Chat() {
  const [thread, setThread] = useState(() =>
    JSON.parse(sessionStorage.viraThread || "[]"),
  );
  const [message, setMessage] = useState(
    () =>
      ({ "?example=ctle": ctleExample, "?example=opamp": example })[
        location.search
      ] || "",
  );
  const box = useRef(),
    log = useRef();
  const { values, messages, transcript } = analyze(thread);
  useEffect(() => {
    history.replaceState(null, "", location.pathname);
  }, []);
  useEffect(() => {
    log.current.scrollTop = log.current.scrollHeight;
    box.current.focus();
  }, [thread]);
  function reset() {
    if (
      thread.length &&
      !confirm("Start a new chat and clear this conversation?")
    )
      return;
    clearThread();
    setThread([]);
    setMessage("");
  }
  function review() {
    let brief = transcript.trim();
    if (sessionStorage.viraBrief !== brief)
      sessionStorage.removeItem("viraDraft");
    sessionStorage.viraBrief = brief;
    sessionStorage.viraValues = JSON.stringify(values);
    location.assign("requirements.html");
  }
  function send(e) {
    e.preventDefault();
    if (!message.trim()) return;
    const next = [...thread, message.trim()];
    sessionStorage.viraThread = JSON.stringify(next);
    setThread(next);
    setMessage("");
  }
  return (
    <>
      <Header reset={reset} />
      <main id="app">
        <div className="threadTitle row">
          <div>
            <a href="./" className="back">
              ← Home
            </a>
            <h1>Design chat</h1>
          </div>
          <span className="sub">Analog IC design</span>
        </div>
        <section
          ref={log}
          id="dialogue"
          role="log"
          aria-label="Circuit conversation"
        >
          <Reply text="What would you like to design? Describe your op-amp or differential CTLE. Include the process, operating point and verification goals." />
          {thread.flatMap((m, j) => [
            <article key={"q" + j} className="mine">
              <p>{m}</p>
            </article>,
            <Reply key={"a" + j} text={messages[j]} />,
          ])}
        </section>
        <div className="chatDock">
          <div className="row" id="actions">
            {thread.length ? (
              <>
                <small>
                  {isEqualizer(transcript)
                    ? "Differential CTLE · Architecture preview"
                    : values.spec.filter(Boolean).length +
                      " of 6 targets specified · Missing values use demo defaults"}
                </small>
                <button id="reviewChat" className="link" onClick={review}>
                  Review design prompt →
                </button>
              </>
            ) : (
              ["an op-amp", "a CTLE"].map((k, j) => (
                <button
                  key={k}
                  id={j ? "eqSample" : "sample"}
                  className="chip"
                  onClick={() => {
                    setMessage(j ? ctleExample : example);
                    box.current.focus();
                  }}
                >
                  Try {k} example
                </button>
              ))
            )}
          </div>
          <form className="in flex" id="write" onSubmit={send}>
            <textarea
              ref={box}
              id="message"
              placeholder="Describe your circuit or change a value…"
              aria-label="Message design assistant"
              rows="2"
              maxLength="3000"
              required
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  e.currentTarget.form.requestSubmit();
                }
              }}
            />
            <button aria-label="Send message" className="circle primary">
              <Icon name="send" />
            </button>
          </form>
          <div className="row sub">
            <span>Scripted demo · Check values before simulation</span>
            <span>Shift + Enter for a new line</span>
          </div>
        </div>
      </main>
    </>
  );
}
function Reply({ text }) {
  return (
    <article>
      <span className="mark">
        <Icon name="spark" />
      </span>
      <div>
        <b>Circuit Lab</b>
        <p>{text}</p>
      </div>
    </article>
  );
}
function validate(text, parsed, d) {
  const design = parseDesign(text);
  const names = [
    "supply",
    "CL",
    "gain",
    "bandwidth",
    "phase margin",
    "power",
    "Cc",
    "channel length",
    ...d.sizes.map((_, j) => "M" + (j + 1)),
  ];
  const values = (x) => [...x.spec, x.cc, x.length, ...x.sizes];
  const missing = names.filter((_, j) => !values(design)[j]);
  const defaults = names.filter(
    (_, j) => !values(parsed)[j] && values(design)[j] === values(d)[j],
  );
  if (!/180\s*nm\b/i.test(text))
    missing.push("180 nm process (fixed for this demo)");

  return {
    design,
    invalid: !!missing.length,
    feedback: missing.length
      ? "Check the value and unit for " + missing.join(", ") + "."
      : defaults.length
        ? "Demo defaults used for " + defaults.join(", ") + "."
        : "All component values and targets detected.",
  };
}
export function Review() {
  const str = sessionStorage.viraBrief,
    eq = isEqualizer(str);
  const parsed = sessionStorage.viraValues
      ? JSON.parse(sessionStorage.viraValues)
      : parseDesign(str),
    base = seed(),
    d = {
      ...base,
      spec: base.spec.map((v, j) => parsed.spec[j] || v),
      sizes: base.sizes.map((v, j) => parsed.sizes[j] || v),
      cc: parsed.cc || base.cc,
      length: parsed.length || 0.5,
    };

  const initial = eq ? str : compose(d);
  const [text, set] = useState(sessionStorage.viraDraft ?? initial);
  function change(v) {
    sessionStorage.viraDraft = v;
    set(v);
  }
  const { design, invalid, feedback } = eq
    ? {
        invalid: !isEqualizer(text),
        feedback: isEqualizer(text)
          ? eqSummary(readEQ(text))
          : "Keep CTLE in the prompt to use this preview.",
      }
    : validate(text, parsed, d);
  function create() {
    const list = projects();
    list.unshift(
      eq
        ? {
            name: "Differential CTLE",
            rev: 1,
            eq: readEQ(text),
            brief: text.trim(),
            approved: false,
          }
        : {
            ...base,
            ...design,
            name: "Two-stage op-amp " + (list.length + 1),
            originalBrief: str,
            brief: text,
            data: null,
            approved: false,
          },
    );
    localStorage.viraDemo = JSON.stringify(list);
    localStorage.viraCurrent = "0";
    clearThread();
    location.replace("./#studio");
  }
  const [analysis, setAnalysis] = useState(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [architecture, setArchitecture] = useState(null);
  const [generatingArch, setGeneratingArch] = useState(false);
  const [schematic, setSchematic] = useState(null);
  const [generatingSch, setGeneratingSch] = useState(false);
  const [selectedCompId, setSelectedCompId] = useState(null);
  const [netlistText, setNetlistText] = useState("");
  const [sizing, setSizing] = useState(null);
  const [generatingSizing, setGeneratingSizing] = useState(false);
  const [simulation, setSimulation] = useState(null);
  const [runningSim, setRunningSim] = useState(false);
  const [verification, setVerification] = useState(null);
  const [runningVerif, setRunningVerif] = useState(false);
  const [apiError, setApiError] = useState("");
  const [designId, setDesignId] = useState(
    () => sessionStorage.circuitLabDesignId || null,
  );

  useEffect(() => {
    const existingId = sessionStorage.circuitLabDesignId;
    if (!existingId) return;
    getRequirements(existingId)
      .then((res) => {
        if (res?.requirements) setAnalysis(res.requirements);
      })
      .catch(() => {});
    getArchitecture(existingId)
      .then((res) => {
        if (res?.architecture) setArchitecture(res.architecture);
      })
      .catch(() => {});
    getSchematic(existingId)
      .then((res) => {
        if (res?.schematic) setSchematic(res.schematic);
      })
      .catch(() => {});
    getSizing(existingId)
      .then((res) => {
        if (res?.sizing) setSizing(res.sizing);
      })
      .catch(() => {});
    getSimulation(existingId)
      .then((res) => {
        if (res?.simulation) setSimulation(res.simulation);
      })
      .catch(() => {});
    getVerification(existingId)
      .then((res) => {
        if (res?.verification) setVerification(res.verification);
      })
      .catch(() => {});
  }, []);

  async function runAnalysis() {
    setAnalyzing(true);
    setApiError("");
    try {
      const id =
        designId ||
        (await ensureBackendDesign(
          eq ? "Differential CTLE" : "Circuit Design",
          eq ? "CTLE" : "analog",
        ));
      setDesignId(id);
      const res = await analyzeRequirements(id, text);
      setAnalysis(res.requirements);
    } catch (err) {
      setApiError(err.message || "Backend analysis failed.");
    } finally {
      setAnalyzing(false);
    }
  }

  async function saveEdits() {
    if (!designId || !analysis) return;
    setApiError("");
    try {
      const res = await updateRequirements(designId, {
        circuit_type: analysis.circuit_type,
        pdk_name: analysis.pdk_name,
        supply_voltage: analysis.supply_voltage,
        clarification_questions: analysis.clarification_questions,
      });
      setAnalysis(res.requirements);
    } catch (err) {
      setApiError(err.message || "Failed to save edits.");
    }
  }

  async function approveSpec() {
    if (!designId) return;
    setApiError("");
    try {
      const res = await approveRequirements(designId);
      setAnalysis(res.requirements);
    } catch (err) {
      setApiError(err.message || "Failed to approve specification.");
    }
  }

  async function runArchitectureGen() {
    if (!designId) return;
    setGeneratingArch(true);
    setApiError("");
    try {
      const res = await generateArchitecture(designId);
      setArchitecture(res.architecture);
    } catch (err) {
      setApiError(err.message || "Architecture generation failed.");
    } finally {
      setGeneratingArch(false);
    }
  }

  async function saveArchEdits() {
    if (!designId || !architecture) return;
    setApiError("");
    try {
      const res = await updateArchitecture(designId, {
        recommended_topology: architecture.recommended_topology,
        topology_rationale: architecture.topology_rationale,
      });
      setArchitecture(res.architecture);
    } catch (err) {
      setApiError(err.message || "Failed to save architecture edits.");
    }
  }

  async function approveArch() {
    if (!designId) return;
    setApiError("");
    try {
      const res = await approveArchitecture(designId);
      setArchitecture(res.architecture);
    } catch (err) {
      setApiError(err.message || "Failed to approve architecture.");
    }
  }

  async function runSchematicGen() {
    if (!designId) return;
    setGeneratingSch(true);
    setApiError("");
    try {
      const res = await generateSchematic(designId);
      setSchematic(res.schematic);
      setSelectedCompId(res.schematic?.components?.[0]?.id || null);
    } catch (err) {
      setApiError(err.message || "Schematic generation failed.");
    } finally {
      setGeneratingSch(false);
    }
  }

  async function saveSchEdits() {
    if (!designId || !schematic) return;
    setApiError("");
    try {
      const res = await updateSchematic(designId, {
        components: schematic.components,
        nets: schematic.nets,
      });
      setSchematic(res.schematic);
    } catch (err) {
      setApiError(err.message || "Failed to save schematic.");
    }
  }

  async function approveSch() {
    if (!designId) return;
    setApiError("");
    try {
      const res = await approveSchematic(designId);
      setSchematic(res.schematic);
    } catch (err) {
      setApiError(err.message || "Failed to approve schematic.");
    }
  }

  async function exportSpice() {
    if (!designId) return;
    setApiError("");
    try {
      const res = await getNetlist(designId);
      setNetlistText(res.netlist);
    } catch (err) {
      setApiError(err.message || "Failed to export SPICE netlist.");
    }
  }

  async function runSizingGen() {
    if (!designId) return;
    setGeneratingSizing(true);
    setApiError("");
    try {
      const res = await generateSizing(designId);
      setSizing(res.sizing);
    } catch (err) {
      setApiError(err.message || "Device sizing failed.");
    } finally {
      setGeneratingSizing(false);
    }
  }

  async function runSweepOpt() {
    if (!designId) return;
    setApiError("");
    try {
      const res = await optimizeSizing(designId, {
        objective: { objective: "maximize_bandwidth" },
        target_component_ref: "M1",
      });
      setSizing(res.sizing);
    } catch (err) {
      setApiError(err.message || "Optimization failed.");
    }
  }

  async function applySizingToSch() {
    if (!designId) return;
    setApiError("");
    try {
      const res = await applySizing(designId);
      setSizing(res.sizing);
      const schRes = await getSchematic(designId);
      if (schRes?.schematic) setSchematic(schRes.schematic);
    } catch (err) {
      setApiError(err.message || "Failed to apply sizing.");
    }
  }

  async function rejectSizingProposal() {
    if (!designId) return;
    setApiError("");
    try {
      const res = await rejectSizing(designId);
      setSizing(res.sizing);
    } catch (err) {
      setApiError(err.message || "Failed to reject sizing.");
    }
  }

  async function executeSim() {
    if (!designId) return;
    setRunningSim(true);
    setApiError("");
    try {
      const res = await runSimulation(designId);
      setSimulation(res.simulation);
    } catch (err) {
      setApiError(err.message || "Simulation failed.");
    } finally {
      setRunningSim(false);
    }
  }

  async function executeVerif() {
    if (!designId) return;
    setRunningVerif(true);
    setApiError("");
    try {
      const res = await runVerification(designId);
      setVerification(res.verification);
    } catch (err) {
      setApiError(err.message || "Verification failed.");
    } finally {
      setRunningVerif(false);
    }
  }

  function updateQuestionAnswer(qId, answer) {
    setAnalysis((prev) => ({
      ...prev,
      clarification_questions: prev.clarification_questions.map((q) =>
        q.id === qId ? { ...q, answer } : q,
      ),
    }));
  }

  return (
    <>
      <Header />
      <main id="app" className="review">
        <a href="chat.html" className="back">
          ← Back to chat
        </a>
        <h1>Review your {eq ? "CTLE" : "design"} prompt</h1>
        <p className="muted">
          {eq
            ? "Check the I/O rating, operating voltages and bandwidth target before continuing."
            : "Edit the values directly in the prompt. Keep the component names and units so the studio can read them."}
        </p>
        <section className="card promptCard">
          <div className="row">
            <label htmlFor="designText" className="eyebrow">
              {eq ? "DIFFERENTIAL CTLE" : "CIRCUIT PROMPT"}
            </label>
            <button
              className="link"
              id="resetPrompt"
              onClick={() => change(initial)}
            >
              Reset prompt
            </button>
          </div>
          <textarea
            id="designText"
            spellCheck={false}
            aria-describedby="feedback"
            value={text}
            onChange={(e) => change(e.target.value)}
          />
          <div
            id="feedback"
            aria-live="polite"
            className={invalid ? "fail" : "muted"}
          >
            {feedback}
          </div>
          <div className="row">
            {eq ? (
              <small>Architecture preview · No PDK connected</small>
            ) : (
              <details>
                <summary>Original brief</summary>
                <p className="quote">{str}</p>
              </details>
            )}
            <div className="flex wrap">
              <button
                id="analyzeRequirements"
                onClick={runAnalysis}
                disabled={analyzing || !text.trim()}
              >
                {analyzing ? "Analyzing..." : "Analyze requirements"}
              </button>
              <button
                className="primary"
                id="continueDesign"
                disabled={invalid}
                onClick={create}
              >
                Continue to Design Studio →
              </button>
            </div>
          </div>
          {apiError && <p className="fail">{apiError}</p>}
        </section>

        {analysis && (
          <section className="card promptCard" aria-label="Extracted requirements">
            <div className="row">
              <span className="eyebrow">REQUIREMENTS ANALYSIS</span>
              <small>
                {analysis.approved ? "Approved" : "Draft"} · {analysis.extraction_source}
              </small>
            </div>

            <div className="flex wrap">
              <label>
                Circuit Type
                <input
                  value={analysis.circuit_type || ""}
                  onChange={(e) =>
                    setAnalysis({ ...analysis, circuit_type: e.target.value })
                  }
                />
              </label>
              <label>
                PDK
                <input
                  value={analysis.pdk_name || ""}
                  onChange={(e) =>
                    setAnalysis({ ...analysis, pdk_name: e.target.value })
                  }
                />
              </label>
              <label>
                Supply Voltage
                <input
                  value={analysis.supply_voltage || ""}
                  onChange={(e) =>
                    setAnalysis({ ...analysis, supply_voltage: e.target.value })
                  }
                />
              </label>
            </div>

            {analysis.electrical_specifications?.length > 0 && (
              <div>
                <h3>Extracted Specifications</h3>
                <ul>
                  {analysis.electrical_specifications.map((s, i) => (
                    <li key={i}>
                      <strong>{s.name}:</strong> {s.value ?? "Unspecified"}{" "}
                      {s.unit || ""} {s.ambiguous ? "(Ambiguous)" : ""}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {analysis.missing_parameters?.length > 0 && (
              <div>
                <h3>Missing Parameters</h3>
                <p className="muted">{analysis.missing_parameters.join(", ")}</p>
              </div>
            )}

            {analysis.ambiguous_values?.length > 0 && (
              <div>
                <h3>Ambiguous Values</h3>
                <ul>
                  {analysis.ambiguous_values.map((a, i) => (
                    <li key={i}>{a}</li>
                  ))}
                </ul>
              </div>
            )}

            {analysis.pdk_compatibility_questions?.length > 0 && (
              <div>
                <h3>PDK Compatibility Questions</h3>
                <ul>
                  {analysis.pdk_compatibility_questions.map((q, i) => (
                    <li key={i}>{q}</li>
                  ))}
                </ul>
              </div>
            )}

            {analysis.clarification_questions?.length > 0 && (
              <div>
                <h3>Clarification Questions</h3>
                {analysis.clarification_questions.map((q) => (
                  <div key={q.id}>
                    <p>{q.question}</p>
                    <input
                      placeholder="Enter answer..."
                      value={q.answer || ""}
                      onChange={(e) => updateQuestionAnswer(q.id, e.target.value)}
                    />
                  </div>
                ))}
              </div>
            )}

            <div className="row">
              <button onClick={saveEdits}>Save edits & answers</button>
              <div className="flex wrap">
                <button className="primary" onClick={approveSpec}>
                  {analysis.approved ? "Approved ✓" : "Approve specification"}
                </button>
                {analysis.approved && (
                  <button
                    id="generateArchitecture"
                    onClick={runArchitectureGen}
                    disabled={generatingArch}
                  >
                    {generatingArch ? "Generating..." : "Generate architecture"}
                  </button>
                )}
              </div>
            </div>
          </section>
        )}

        {architecture && (
          <section className="card promptCard" aria-label="Circuit architecture">
            <div className="row">
              <span className="eyebrow">CIRCUIT ARCHITECTURE</span>
              <small>
                Status: {architecture.status} ·{" "}
                {architecture.provenance?.extraction_source || "deterministic"}
              </small>
            </div>

            <label>
              Recommended Topology
              <input
                value={architecture.recommended_topology || ""}
                onChange={(e) =>
                  setArchitecture({
                    ...architecture,
                    recommended_topology: e.target.value,
                  })
                }
              />
            </label>
            <label>
              Topology Rationale
              <textarea
                value={architecture.topology_rationale || ""}
                onChange={(e) =>
                  setArchitecture({
                    ...architecture,
                    topology_rationale: e.target.value,
                  })
                }
              />
            </label>

            {architecture.blocks?.length > 0 && (
              <div>
                <h3>Circuit Blocks ({architecture.blocks.length})</h3>
                <ul>
                  {architecture.blocks.map((b) => (
                    <li key={b.id}>
                      <strong>{b.name}:</strong> {b.role}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {architecture.sub_cells?.length > 0 && (
              <div>
                <h3>Sub-cells ({architecture.sub_cells.length})</h3>
                <ul>
                  {architecture.sub_cells.map((s) => (
                    <li key={s.id}>
                      <strong>{s.name}:</strong> {s.purpose}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {architecture.connections?.length > 0 && (
              <div>
                <h3>Block Connectivity</h3>
                <ul>
                  {architecture.connections.map((c) => (
                    <li key={c.id}>
                      <code>{c.source_block_id}.{c.source_port}</code> →{" "}
                      <code>{c.destination_block_id}.{c.destination_port}</code> (
                      {c.signal_name})
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {architecture.feasibility_checks?.length > 0 && (
              <div>
                <h3>Feasibility Checks</h3>
                <ul>
                  {architecture.feasibility_checks.map((f) => (
                    <li key={f.id}>
                      <strong>[{f.status}] {f.category}:</strong> {f.summary}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {architecture.alternatives?.length > 0 && (
              <div>
                <h3>Alternatives</h3>
                <ul>
                  {architecture.alternatives.map((a) => (
                    <li key={a.id}>
                      <strong>{a.name}:</strong> {a.summary}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div className="row">
              <button onClick={saveArchEdits}>Save architecture edits</button>
              <div className="flex wrap">
                <button className="primary" onClick={approveArch}>
                  {architecture.approved ? "Architecture Approved ✓" : "Approve architecture"}
                </button>
                {architecture.approved && (
                  <button
                    id="generateSchematic"
                    onClick={runSchematicGen}
                    disabled={generatingSch}
                  >
                    {generatingSch ? "Generating..." : "Generate schematic"}
                  </button>
                )}
              </div>
            </div>
          </section>
        )}

        {schematic && (
          <section className="card promptCard" aria-label="Electrical schematic">
            <div className="row">
              <span className="eyebrow">ELECTRICAL SCHEMATIC</span>
              <small>
                Rev {schematic.revision} · {schematic.status} · ERC:{" "}
                {schematic.validation?.valid ? "Valid" : "Errors"}
              </small>
            </div>

            <div className="eqDiagram in">
              <svg viewBox="0 0 600 400" role="img" aria-label="Generated electrical schematic">
                {schematic.components.map((c) => {
                  const sel = c.id === selectedCompId;
                  return (
                    <g
                      key={c.id}
                      onClick={() => setSelectedCompId(c.id)}
                      style={{ cursor: "pointer" }}
                    >
                      <rect
                        x={c.x}
                        y={c.y}
                        width="110"
                        height="48"
                        rx="8"
                        stroke={sel ? "var(--accent, #4f8cff)" : "var(--wire)"}
                        strokeWidth={sel ? "2.5" : "1.5"}
                        fill="var(--bg)"
                      />
                      <text x={c.x + 55} y={c.y + 20} fontWeight="bold" textAnchor="middle">
                        {c.ref_des}
                      </text>
                      <text x={c.x + 55} y={c.y + 38} fill="var(--sub)" textAnchor="middle" fontSize="11">
                        {c.component_type}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>

            {selectedCompId && (() => {
              const comp = schematic.components.find((c) => c.id === selectedCompId);
              if (!comp) return null;
              return (
                <div>
                  <h3>Selected Component: {comp.ref_des}</h3>
                  <label>
                    Model Name
                    <input
                      value={comp.model_name || ""}
                      placeholder="Unresolved PDK model"
                      onChange={(e) =>
                        setSchematic({
                          ...schematic,
                          components: schematic.components.map((item) =>
                            item.id === comp.id
                              ? { ...item, model_name: e.target.value || null }
                              : item,
                          ),
                        })
                      }
                    />
                  </label>
                  <p className="muted">
                    Pins: {comp.pins.map((p) => `${p.name}→${p.net_id || "NC"}`).join(", ")}
                  </p>
                </div>
              );
            })()}

            {schematic.cells?.length > 0 && (
              <div>
                <h3>Hierarchical Sub-cells ({schematic.cells.length})</h3>
                <ul>
                  {schematic.cells.map((cell) => (
                    <li key={cell.id}>
                      <strong>{cell.name}</strong> ({cell.components.length} internal components)
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {schematic.unresolved_parameters?.length > 0 && (
              <div>
                <h3>Unresolved Parameters ({schematic.unresolved_parameters.length})</h3>
                <p className="muted">
                  {schematic.unresolved_parameters
                    .slice(0, 6)
                    .map((u) => `${u.ref_des}.${u.parameter_name}`)
                    .join(", ")}
                </p>
              </div>
            )}

            <div className="row">
              <button onClick={saveSchEdits}>Save & revalidate</button>
              <div className="flex wrap">
                <button onClick={exportSpice}>Export SPICE netlist</button>
                <button className="primary" onClick={approveSch}>
                  {schematic.approved ? "Schematic Approved ✓" : "Approve schematic"}
                </button>
                {schematic.approved && (
                  <button
                    id="generateSizing"
                    onClick={runSizingGen}
                    disabled={generatingSizing}
                  >
                    {generatingSizing ? "Sizing..." : "Generate device sizing"}
                  </button>
                )}
              </div>
            </div>

            {netlistText && (
              <pre style={{ overflowX: "auto", padding: "12px" }}>{netlistText}</pre>
            )}
          </section>
        )}

        {sizing && (
          <section className="card promptCard" aria-label="Device sizing">
            <div className="row">
              <span className="eyebrow">DEVICE SIZING & OPTIMIZATION</span>
              <small>
                Rev {sizing.revision} · {sizing.status} · PDK:{" "}
                {sizing.pdk_authoritative ? "Validated" : "Unverified"}
              </small>
            </div>

            <ul>
              {sizing.component_sizings.map((cs) => (
                <li key={cs.component_id}>
                  <strong>{cs.ref_des}</strong> ({cs.component_type}) —{" "}
                  <code>[{cs.pdk_validation_status}]</code>{" "}
                  {JSON.stringify(cs.proposed_parameters)} ·{" "}
                  <span className="muted">{cs.explanation}</span>
                </li>
              ))}
            </ul>

            {sizing.optimization_runs?.length > 0 && (
              <div>
                <h3>Optimization Runs ({sizing.optimization_runs.length})</h3>
                <p className="muted">
                  Latest: {sizing.optimization_runs[sizing.optimization_runs.length - 1].objective} (
                  {sizing.optimization_runs[sizing.optimization_runs.length - 1].method})
                </p>
              </div>
            )}

            <div className="row">
              <button onClick={runSweepOpt}>Run W sweep optimization</button>
              <div className="flex wrap">
                <button onClick={rejectSizingProposal}>Reject sizing</button>
                <button className="primary" onClick={applySizingToSch}>
                  {sizing.status === "applied" ? "Applied ✓" : "Apply to schematic"}
                </button>
                {schematic?.approved && (
                  <button onClick={executeSim} disabled={runningSim}>
                    {runningSim ? "Running SPICE..." : "Run simulation"}
                  </button>
                )}
              </div>
            </div>
          </section>
        )}

        {simulation && (
          <section className="card promptCard" aria-label="Simulation results">
            <div className="row">
              <span className="eyebrow">SIMULATION</span>
              <small>
                {simulation.simulator_name} · {simulation.status}
              </small>
            </div>
            {simulation.warnings?.length > 0 && (
              <ul>
                {simulation.warnings.map((w, i) => (
                  <li key={i} className="muted">{w}</li>
                ))}
              </ul>
            )}
            {simulation.testbenches?.map((tb) => (
              <details key={tb.sim_type}>
                <summary>
                  {tb.title} ({tb.ready_to_run ? "Ready" : "Blocked"})
                </summary>
                <pre style={{ overflowX: "auto", padding: "12px" }}>{tb.spice_deck}</pre>
              </details>
            ))}
            {schematic?.approved && (
              <div className="row">
                <button onClick={executeVerif} disabled={runningVerif}>
                  {runningVerif ? "Verifying..." : "Run verification"}
                </button>
              </div>
            )}
          </section>
        )}

        {verification && (
          <section className="card promptCard" aria-label="Verification results">
            <div className="row">
              <span className="eyebrow">VERIFICATION & SIGN-OFF</span>
              <small>
                {verification.status} · Signoff:{" "}
                {verification.signoff_ready ? "Ready ✓" : "Blocked"}
              </small>
            </div>
            <ul>
              {verification.checks.map((c) => (
                <li key={c.id}>
                  <strong>[{c.status}] {c.category}:</strong> {c.summary}
                </li>
              ))}
            </ul>
          </section>
        )}
        {designId && <WorkflowDashboard designId={designId} promptText={text} />}
      </main>
    </>
  );
}
