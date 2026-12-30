import { useState } from "react";
import { request } from "../../api";
import StudioHeader from "../design-studio/StudioHeader";
import StudioCopilot from "../design-studio/StudioCopilot";
import DesignTargetsDashboard from "../shared/DesignTargetsDashboard";
import WaveformViewer from "../shared/WaveformViewer";
import RevisionHistoryTable from "../shared/RevisionHistoryTable";

export default function SimulationPage({
  run,
  spec,
  architecture,
  revision,
  revisions,
  onRevisionChange,
  metaLine,
  onBackToChat,
  onOpenArchitecture,
}) {
  const [execState, setExecState] = useState("Ready to simulate");
  const [analysisType, setAnalysisType] = useState("transient");
  const [simResult, setSimResult] = useState(null);
  const [simError, setSimError] = useState("");
  const [logs, setLogs] = useState("");
  const [customTargets, setCustomTargets] = useState(null);

  const circuitName = spec.name || spec.circuit_type || "Circuit Design";

  async function handleRunSimulation() {
    setSimError("");
    setExecState("Preparing testbench");
    try {
      setExecState("Validating netlist");
      const designId = run.design_id || sessionStorage.circuitLabDesignId;
      if (!designId) {
        throw new Error(
          "No backend design ID is linked to this workflow revision. Simulation requires an active design ID.",
        );
      }
      setExecState("Running simulation");
      const res = await request(`/designs/${encodeURIComponent(designId)}/simulation/run`, {
        method: "POST",
        body: JSON.stringify({
          analysis_type: analysisType,
          netlist: architecture.netlist || "",
        }),
      });
      setExecState("Processing results");
      setSimResult(res);
      setLogs(res.logs || res.raw_output || JSON.stringify(res, null, 2));
      setExecState(res.status === "failed" ? "Simulation failed" : "Simulation completed");
    } catch (err) {
      setSimError(err.message || "Simulation execution failed.");
      setExecState("Simulation failed");
    }
  }

  const effectiveArch = customTargets
    ? { ...architecture, targets: { ...architecture.targets, ...customTargets } }
    : architecture;

  const revRows = (revisions || [revision]).map((r) => ({
    revision: r,
    simStatus: r === revision && simResult ? (simError ? "Failed" : "Completed") : "Not Simulated",
    verificationStatus: "Pending",
    timestamp: r === revision && simResult ? new Date().toLocaleString() : "—",
    changes: "Approved architecture revision",
  }));

  return (
    <section className="ds-page" aria-label="Simulation">
      <StudioHeader
        circuitName={circuitName}
        revision={revision}
        revisions={revisions}
        onRevisionChange={onRevisionChange}
        metaLine={metaLine}
        onBackToChat={onBackToChat}
        onOpenArchitecture={onOpenArchitecture}
        onRunSimulation={handleRunSimulation}
      />

      <div className="ds-layout">
        <div className="ds-left">
          {/* Execution Status & Analysis Selector */}
          <section className="ds-section" style={{ padding: 14 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 12 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <strong>Execution Status:</strong>
                <span
                  className={`ds-badge ${
                    execState === "Simulation completed"
                      ? "ok"
                      : execState === "Simulation failed"
                        ? "warn"
                        : ""
                  }`}
                >
                  {execState}
                </span>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <label htmlFor="sim-analysis" className="muted" style={{ fontSize: 13 }}>
                  Analysis:
                </label>
                <select
                  id="sim-analysis"
                  value={analysisType}
                  onChange={(e) => setAnalysisType(e.target.value)}
                  style={{ width: "auto", marginTop: 0, padding: "5px 10px", fontSize: 13 }}
                >
                  <option value="transient">Transient Analysis</option>
                  <option value="ac">AC Analysis</option>
                  <option value="dc_op">DC Operating Point</option>
                  <option value="dc_sweep">DC Sweep</option>
                  <option value="noise">Noise Analysis</option>
                  <option value="temp">Temperature Sweep</option>
                </select>
              </div>
            </div>
            {simError && (
              <p role="alert" style={{ color: "var(--red)", marginTop: 10, fontSize: 13 }}>
                {simError}
              </p>
            )}
          </section>

          <DesignTargetsDashboard
            spec={spec}
            architecture={effectiveArch}
            simResults={simResult}
            onUpdateTargets={setCustomTargets}
          />

          <WaveformViewer
            waveforms={simResult?.waveforms || []}
            xLabel={analysisType === "ac" ? "Frequency (Hz)" : "Time (s)"}
            yLabel="Voltage (V) / Gain (dB)"
            title={`Simulation Waveforms (${analysisType.toUpperCase()})`}
          />

          <RevisionHistoryTable
            revisions={revRows}
            currentRevision={revision}
            onSelectRevision={onRevisionChange}
          />

          {logs && (
            <details className="ds-section" style={{ padding: 14 }}>
              <summary style={{ cursor: "pointer", fontWeight: 600 }}>ngspice Execution Logs</summary>
              <pre style={{ marginTop: 10, fontSize: 12, maxHeight: 240, overflow: "auto" }}>{logs}</pre>
            </details>
          )}
        </div>

        <div className="ds-right">
          <StudioCopilot
            spec={spec}
            architecture={effectiveArch}
            revision={revision}
            onRunSimulation={handleRunSimulation}
          />
        </div>
      </div>
    </section>
  );
}
