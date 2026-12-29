import { useState, useEffect } from "react";
import { Header } from "./ui";
import "./assistant.css";
import {
  listProjects,
  createProject,
  listProjectDesigns,
  createDesign,
  analyzeRequirements,
  getRequirements,
  approveRequirements,
  searchKnowledgeBase,
  getKnowledgeBaseAsset,
  generateArchitecture,
  getArchitecture,
  approveArchitecture,
  sendChatMessage,
} from "./api";

const STAGES = [
  { id: 1, key: "requirements", label: "1. Requirements" },
  { id: 2, key: "research", label: "2. Research & IP" },
  { id: 3, key: "pdk", label: "3. PDK Compatibility" },
  { id: 4, key: "architecture", label: "4. Architecture" },
];

export default function Assistant() {
  const [projects, setProjects] = useState([]);
  const [activeProjectId, setActiveProjectId] = useState("");
  const [designId, setDesignId] = useState(
    () => sessionStorage.circuitLabDesignId || "",
  );
  const [newProjName, setNewProjName] = useState("");

  const [activeStage, setActiveStage] = useState(1);
  const [showContext, setShowContext] = useState(true);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const [messages, setMessages] = useState([
    {
      role: "assistant",
      text: "Describe the analog circuit you want to design. Include its intended function, performance targets, power constraints and available process technology if known.",
    },
  ]);

  const [reqs, setReqs] = useState(null);
  const [ipDecision, setIpDecision] = useState(null);
  const [inspectedAsset, setInspectedAsset] = useState(null);
  const [arch, setArch] = useState(null);

  useEffect(() => {
    listProjects()
      .then((list) => {
        setProjects(list);
        if (list.length > 0 && !activeProjectId) {
          setActiveProjectId(list[0].id);
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!designId) return;
    sessionStorage.circuitLabDesignId = designId;
    getRequirements(designId)
      .then((r) => {
        if (r?.requirements) {
          setReqs(r.requirements);
          if (r.requirements.approved) setActiveStage((s) => Math.max(s, 2));
        }
      })
      .catch(() => {});
    getArchitecture(designId)
      .then((r) => {
        if (r?.architecture) {
          setArch(r.architecture);
          setActiveStage(4);
        }
      })
      .catch(() => {});
  }, [designId]);

  async function handleCreateProject() {
    const name = newProjName.trim() || `Circuit Project ${projects.length + 1}`;
    setError("");
    try {
      const p = await createProject(name);
      const d = await createDesign(p.id, name, "analog");
      setProjects([p, ...projects]);
      setActiveProjectId(p.id);
      setDesignId(d.id);
      setReqs(null);
      setIpDecision(null);
      setArch(null);
      setActiveStage(1);
      setNewProjName("");
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSelectProject(projId) {
    setActiveProjectId(projId);
    setError("");
    try {
      const designs = await listProjectDesigns(projId);
      if (designs.length > 0) {
        setDesignId(designs[0].id);
      } else {
        const d = await createDesign(projId, "Primary Design", "analog");
        setDesignId(d.id);
      }
    } catch (err) {
      setError(err.message);
    }
  }

  async function ensureActiveDesign() {
    if (designId) return designId;
    const p = await createProject("Circuit Lab Project");
    const d = await createDesign(p.id, "Primary Design", "analog");
    setProjects([p, ...projects]);
    setActiveProjectId(p.id);
    setDesignId(d.id);
    return d.id;
  }

  async function handleSend() {
    const msg = input.trim();
    if (!msg || busy) return;
    setInput("");
    setError("");
    setBusy(true);
    setMessages((prev) => [...prev, { role: "user", text: msg }]);

    try {
      const id = await ensureActiveDesign();
      const chatRes = await sendChatMessage(msg, id);
      setMessages((prev) => [...prev, { role: "assistant", text: chatRes.reply }]);

      if (chatRes.intent === "new_design" || chatRes.intent === "parameter_update") {
        const reqRes = await analyzeRequirements(id, msg);
        setReqs(reqRes.requirements);
        setActiveStage(1);
      }
      if (chatRes.ip_decision) {
        setIpDecision(chatRes.ip_decision);
      }
    } catch (err) {
      setError(err.message || "Request failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirmRequirements() {
    if (!designId) return;
    setBusy(true);
    setError("");
    try {
      const res = await approveRequirements(designId);
      setReqs(res.requirements);
      setActiveStage(2);
      const kb = await searchKnowledgeBase(res.requirements.circuit_type || "");
      setIpDecision(kb);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: `Requirements confirmed. Knowledge base search complete (${kb.decision}): ${kb.rationale}`,
        },
      ]);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleInspectAsset(id) {
    setError("");
    try {
      const asset = await getKnowledgeBaseAsset(id);
      setInspectedAsset(asset);
      setShowContext(true);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleGenerateArchitecture() {
    if (!designId) return;
    setBusy(true);
    setError("");
    try {
      const res = await generateArchitecture(designId);
      setArch(res.architecture);
      setActiveStage(4);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: `Generated architecture proposal: ${res.architecture.recommended_topology}. Review and approve to continue to Design Studio.`,
        },
      ]);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleApproveArchitecture() {
    if (!designId) return;
    setBusy(true);
    setError("");
    try {
      const res = await approveArchitecture(designId);
      setArch(res.architecture);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: "Architecture approved. Your design is ready for schematic generation.",
        },
      ]);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function stageStatus(key) {
    if (key === "requirements") return reqs?.approved ? "Completed" : reqs ? "Awaiting approval" : "In progress";
    if (key === "research") return ipDecision ? "Completed" : "Not started";
    if (key === "pdk") return reqs?.pdk_validation ? reqs.pdk_validation.validation_status : "Not started";
    if (key === "architecture") return arch?.approved ? "Approved" : arch ? "Awaiting approval" : "Not started";
    return "Not started";
  }

  return (
    <>
      <Header />
      <div className="eaShell">
        {/* Left Sidebar */}
        <aside className="eaSidebar" aria-label="Project context">
          <span className="eyebrow">PROJECT CONTEXT</span>
          <select
            aria-label="Select project"
            value={activeProjectId}
            onChange={(e) => handleSelectProject(e.target.value)}
          >
            {projects.length === 0 && <option value="">No projects yet</option>}
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>

          <div className="flex wrap">
            <input
              value={newProjName}
              placeholder="New project name..."
              onChange={(e) => setNewProjName(e.target.value)}
            />
            <button onClick={handleCreateProject}>New Project</button>
          </div>

          {designId && (
            <small className="muted">Design ID: {designId.slice(0, 8)}…</small>
          )}

          <span className="eyebrow" style={{ marginTop: "8px" }}>
            WORKFLOW STAGES
          </span>
          <ul className="eaStageList">
            {STAGES.map((st) => (
              <li key={st.id}>
                <button
                  className={`eaStageBtn ${activeStage === st.id ? "active" : ""}`}
                  onClick={() => setActiveStage(st.id)}
                >
                  <span>{st.label}</span>
                  <small className="muted">{stageStatus(st.key)}</small>
                </button>
              </li>
            ))}
          </ul>

          {arch?.approved && (
            <button
              className="primary"
              onClick={() => location.assign("requirements.html")}
            >
              Continue to Design Studio →
            </button>
          )}
        </aside>

        {/* Main Area */}
        <main className="eaMain" aria-label="Unified engineering chat">
          <div className="row">
            <span className="eyebrow">ENGINEERING ASSISTANT (STAGES 1–4)</span>
            <button className="link" onClick={() => setShowContext(!showContext)}>
              {showContext ? "Hide details" : "Show details"}
            </button>
          </div>

          <div className="eaMessages">
            {messages.map((m, i) => (
              <div key={i} className={`eaMsg ${m.role}`}>
                {m.text}
              </div>
            ))}

            {reqs && (
              <div className="eaCard" aria-label="Stage 1 Requirements">
                <div className="row">
                  <strong>Stage 1 · Requirements Summary</strong>
                  <small>{reqs.approved ? "Approved ✓" : "Awaiting confirmation"}</small>
                </div>
                <p className="muted">
                  Circuit: {reqs.circuit_type || "Unspecified"} · PDK:{" "}
                  {reqs.pdk_name || "Unspecified"} · Supply:{" "}
                  {reqs.supply_voltage || "Unspecified"}
                </p>
                {reqs.missing_parameters?.length > 0 && (
                  <small className="muted">
                    Missing: {reqs.missing_parameters.join(", ")}
                  </small>
                )}
                {!reqs.approved && (
                  <button
                    className="primary"
                    onClick={handleConfirmRequirements}
                    disabled={busy}
                  >
                    Confirm Requirements & Search IP
                  </button>
                )}
              </div>
            )}

            {ipDecision && (
              <div className="eaCard" aria-label="Stage 2 Research and IP">
                <div className="row">
                  <strong>Stage 2 · Research & IP Discovery ({ipDecision.decision})</strong>
                  <small>{ipDecision.matches?.length || 0} match(es)</small>
                </div>
                <p className="muted">{ipDecision.rationale}</p>
                {ipDecision.matches?.map((m) => (
                  <div key={m.design_id} className="row">
                    <span>
                      <strong>{m.design_id}</strong> {m.design_name} (score{" "}
                      {m.similarity_score})
                    </span>
                    <button onClick={() => handleInspectAsset(m.design_id)}>
                      Inspect IP
                    </button>
                  </div>
                ))}
                {activeStage < 3 && (
                  <button onClick={() => setActiveStage(3)}>
                    Continue to PDK Compatibility →
                  </button>
                )}
              </div>
            )}

            {activeStage >= 3 && reqs?.pdk_validation && (
              <div className="eaCard" aria-label="Stage 3 PDK Compatibility">
                <div className="row">
                  <strong>Stage 3 · PDK Compatibility</strong>
                  <small>{reqs.pdk_validation.validation_status}</small>
                </div>
                <p className="muted">
                  PDK: {reqs.pdk_validation.pdk_name || "Unspecified"} · Source:{" "}
                  {reqs.pdk_validation.metadata_source}
                </p>
                {reqs.pdk_validation.questions?.map((q, i) => (
                  <small key={i} className="muted">• {q}</small>
                ))}
                {!arch && (
                  <button
                    className="primary"
                    onClick={handleGenerateArchitecture}
                    disabled={busy || !reqs.approved}
                  >
                    Generate Architecture Recommendations
                  </button>
                )}
              </div>
            )}

            {arch && (
              <div className="eaCard" aria-label="Stage 4 Architecture">
                <div className="row">
                  <strong>Stage 4 · Circuit Architecture</strong>
                  <small>{arch.approved ? "Approved ✓" : "Awaiting approval"}</small>
                </div>
                <p><strong>Topology:</strong> {arch.recommended_topology}</p>
                <p className="muted">{arch.topology_rationale}</p>
                {!arch.approved ? (
                  <button
                    className="primary"
                    onClick={handleApproveArchitecture}
                    disabled={busy}
                  >
                    Approve Architecture
                  </button>
                ) : (
                  <button
                    className="primary"
                    onClick={() => location.assign("requirements.html")}
                  >
                    Continue to Design Studio →
                  </button>
                )}
              </div>
            )}
          </div>

          {error && <p className="fail">{error}</p>}

          <div className="eaComposer">
            <textarea
              aria-label="Engineering prompt"
              value={input}
              placeholder="Describe your analog circuit, ask to reuse IP, or update a parameter..."
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSend();
                }
              }}
            />
            <button className="primary" onClick={handleSend} disabled={busy}>
              {busy ? "Working..." : "Send"}
            </button>
          </div>
        </main>

        {/* Right Context Panel */}
        {showContext && (
          <aside className="eaContext" aria-label="Stage details">
            <span className="eyebrow">STAGE {activeStage} DETAILS</span>
            {activeStage === 1 && (
              <pre style={{ fontSize: "0.8rem", overflow: "auto" }}>
                {reqs ? JSON.stringify(reqs.electrical_specifications, null, 2) : "No requirements yet."}
              </pre>
            )}
            {activeStage === 2 && (
              <pre style={{ fontSize: "0.8rem", overflow: "auto" }}>
                {inspectedAsset
                  ? JSON.stringify(inspectedAsset, null, 2)
                  : "Click 'Inspect IP' on a match to view full IC01–IC05 details."}
              </pre>
            )}
            {activeStage === 3 && (
              <pre style={{ fontSize: "0.8rem", overflow: "auto" }}>
                {reqs?.pdk_validation
                  ? JSON.stringify(reqs.pdk_validation, null, 2)
                  : "No PDK validation data yet."}
              </pre>
            )}
            {activeStage === 4 && (
              <pre style={{ fontSize: "0.8rem", overflow: "auto" }}>
                {arch ? JSON.stringify(arch.blocks, null, 2) : "No architecture generated yet."}
              </pre>
            )}
          </aside>
        )}
      </div>
    </>
  );
}
