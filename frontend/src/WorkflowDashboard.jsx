import { useState, useEffect } from "react";
import {
  API_BASE_URL,
  getWorkflow,
  startWorkflow,
  resumeWorkflow,
  retryWorkflow,
  approveWorkflowStage,
  rejectWorkflowStage,
  getWorkflowHistory,
  getEngineeringReport,
  getKnowledgeBaseAsset,
} from "./api";

const AGENT_META = {
  requirements: {
    name: "1. Requirements Analysis Agent",
    purpose: "Extracts specs, flags ambiguities, and validates PDK metadata.",
  },
  architecture: {
    name: "2. Circuit Architecture Agent",
    purpose: "Selects topology, decomposes blocks, and identifies sub-cells.",
  },
  schematic: {
    name: "3. Schematic Generation Agent",
    purpose: "Generates transistor-level schematic, nets, ERC, and SPICE netlist.",
  },
  sizing: {
    name: "4. Device Sizing & Optimization Agent",
    purpose: "Computes W/L, R, C, bias currents, and parameter sweeps.",
  },
  simulation: {
    name: "5. Simulation Agent",
    purpose: "Builds SPICE testbenches and runs ngspice when available.",
  },
  verification: {
    name: "6. Verification & Physical Design Agent",
    purpose: "Evaluates ERC, PVT corners, and DRC/LVS readiness.",
  },
};

export default function WorkflowDashboard({ designId, promptText }) {
  const [workflow, setWorkflow] = useState(null);
  const [history, setHistory] = useState([]);
  const [report, setReport] = useState(null);
  const [selectedStage, setSelectedStage] = useState(null);
  const [rejectReason, setRejectReason] = useState("");
  const [aiInfo, setAiInfo] = useState(null);
  const [kbAsset, setKbAsset] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch(`${API_BASE_URL}/health`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => d && setAiInfo(d))
      .catch(() => {});
  }, []);

  async function refreshAll(id) {
    if (!id) return;
    try {
      const [wf, hist, rep] = await Promise.all([
        getWorkflow(id),
        getWorkflowHistory(id),
        getEngineeringReport(id),
      ]);
      setWorkflow(wf);
      setHistory(hist.history || []);
      setReport(rep);
    } catch (err) {
      setError(err.message || "Failed to load workflow.");
    }
  }

  useEffect(() => {
    if (designId) refreshAll(designId);
  }, [designId]);

  async function handleStart() {
    if (!designId || !promptText?.trim()) return;
    setLoading(true);
    setError("");
    try {
      await startWorkflow(designId, promptText);
      await refreshAll(designId);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleResume() {
    if (!designId) return;
    setLoading(true);
    setError("");
    try {
      await resumeWorkflow(designId);
      await refreshAll(designId);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleRetry(stage) {
    if (!designId) return;
    setLoading(true);
    setError("");
    try {
      await retryWorkflow(designId, stage);
      await refreshAll(designId);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleApprove(stage) {
    if (!designId) return;
    setLoading(true);
    setError("");
    try {
      await approveWorkflowStage(designId, stage);
      await refreshAll(designId);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleReject(stage) {
    if (!designId) return;
    setLoading(true);
    setError("");
    try {
      await rejectWorkflowStage(designId, stage, rejectReason || "Rejected by user");
      setRejectReason("");
      await refreshAll(designId);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  if (!designId) return null;

  const artifactMap = report
    ? {
        requirements: report.requirements_summary,
        architecture: report.architecture_summary,
        schematic: report.schematic_summary,
        sizing: report.sizing_summary,
        simulation: report.simulation_summary,
        verification: report.verification_summary,
      }
    : {};

  return (
    <section className="card promptCard" aria-label="Six-agent workflow dashboard">
      <div className="row">
        <span className="eyebrow">SIX-AGENT WORKFLOW ORCHESTRATOR</span>
        <small>
          State: {workflow?.lifecycle_state || "draft"} · Current:{" "}
          {workflow?.current_stage || "requirements"}
        </small>
      </div>

      {aiInfo && (
        <div className="muted" style={{ fontSize: "0.85em" }}>
          AI Engine: <strong>{aiInfo.llm_provider}</strong> ({aiInfo.llm_model}) ·{" "}
          {aiInfo.llm_configured ? "Live LLM" : "Deterministic Fallback"}
        </div>
      )}

      <div className="flex wrap">
        <button onClick={handleStart} disabled={loading || !promptText?.trim()}>
          Start / Restart Workflow
        </button>
        <button className="primary" onClick={handleResume} disabled={loading}>
          Advance / Resume Next Stage
        </button>
        <button onClick={() => refreshAll(designId)} disabled={loading}>
          Refresh
        </button>
      </div>

      {error && <p className="fail">{error}</p>}

      {workflow?.stages && (
        <ul>
          {workflow.stages.map((st) => {
            const meta = AGENT_META[st.stage] || { name: st.stage, purpose: "" };
            return (
              <li key={st.stage} style={{ marginBottom: "8px" }}>
                <strong>{meta.name}</strong> — <code>[{st.status}]</code>{" "}
                {st.approved ? "✓ Approved" : ""} {st.stale ? "(Stale)" : ""} · Rev{" "}
                {st.revision}
                <div className="muted">{meta.purpose}</div>
                {st.error && <div className="fail">Error: {st.error}</div>}
                <div className="flex wrap">
                  <button onClick={() => setSelectedStage(st.stage)}>
                    Inspect Artifact
                  </button>
                  {st.status === "review" && (
                    <>
                      <button
                        className="primary"
                        onClick={() => handleApprove(st.stage)}
                        disabled={loading}
                      >
                        Approve
                      </button>
                      <button
                        onClick={() => handleReject(st.stage)}
                        disabled={loading}
                      >
                        Reject
                      </button>
                    </>
                  )}
                  {(st.status === "failed" || st.status === "blocked" || st.status === "stale") && (
                    <button onClick={() => handleRetry(st.stage)} disabled={loading}>
                      Retry
                    </button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}

      <label>
        Rejection Reason (optional)
        <input
          value={rejectReason}
          placeholder="Reason for rejecting a stage..."
          onChange={(e) => setRejectReason(e.target.value)}
        />
      </label>

      {selectedStage && (
        <div>
          <h3>Artifact Viewer: {selectedStage}</h3>
          <pre style={{ maxHeight: "260px", overflow: "auto", padding: "10px" }}>
            {artifactMap[selectedStage]
              ? JSON.stringify(artifactMap[selectedStage], null, 2)
              : "No artifact generated yet."}
          </pre>
        </div>
      )}

      {history.length > 0 && (
        <details>
          <summary>Workflow History ({history.length} events)</summary>
          <ul>
            {history.map((h, i) => (
              <li key={i}>
                <code>{h.timestamp}</code> — <strong>{h.action}</strong> ({h.stage}){" "}
                {h.detail ? `: ${h.detail}` : ""}
              </li>
            ))}
          </ul>
        </details>
      )}

      <details>
        <summary>Reference IP Asset Inspector (IC01–IC05)</summary>
        <div className="flex wrap" style={{ marginTop: "8px" }}>
          {["IC01", "IC02", "IC03", "IC04", "IC05"].map((id) => (
            <button
              key={id}
              onClick={() =>
                getKnowledgeBaseAsset(id)
                  .then(setKbAsset)
                  .catch((e) => setError(e.message))
              }
            >
              {id}
            </button>
          ))}
        </div>
        {kbAsset && (
          <div style={{ marginTop: "8px" }}>
            <strong>
              {kbAsset.design_id}: {kbAsset.design_name}
            </strong>{" "}
            <code>[{kbAsset.extraction_status}]</code> (pp. {kbAsset.pages.join(", ")})
            <p className="muted">{kbAsset.functional_description}</p>
            <p>
              <strong>Design Rules:</strong> {kbAsset.design_rules}
            </p>
            {kbAsset.limitations?.length > 0 && (
              <p className="muted">
                <strong>Limitations:</strong> {kbAsset.limitations.join(" ")}
              </p>
            )}
            {kbAsset.spice_netlist?.raw_text && (
              <pre style={{ maxHeight: "180px", overflow: "auto", padding: "8px" }}>
                {kbAsset.spice_netlist.raw_text}
              </pre>
            )}
          </div>
        )}
      </details>
    </section>
  );
}
