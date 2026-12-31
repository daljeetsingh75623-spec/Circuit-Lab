import RunResults from "../simulation/RunResults";
import StudioHeader from "../design-studio/StudioHeader";
import StudioCopilot from "../design-studio/StudioCopilot";
import RevisionHistoryTable from "../shared/RevisionHistoryTable";

function downloadFile(filename, content, mime = "text/plain;charset=utf-8") {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function runClientValidation(architecture = {}) {
  const devices = architecture.devices || [];
  const netlist = architecture.netlist || "";
  const checks = [];

  checks.push({
    name: "Approved netlist present",
    expected: "Non-empty SPICE netlist",
    observed: netlist.trim() ? `${netlist.split("\n").length} lines` : "Empty",
    status: netlist.trim() ? "PASS" : "FAIL",
    severity: "Critical",
    explanation: netlist.trim()
      ? "SPICE netlist is present."
      : "No SPICE netlist found.",
    action: netlist.trim() ? "None" : "Regenerate circuit netlist.",
  });

  const ids = devices.map((d) => d.id);
  const hasDup = new Set(ids).size !== ids.length;
  checks.push({
    name: "Duplicate Component Identifiers",
    expected: "Unique device IDs",
    observed: hasDup ? "Duplicates detected" : `${ids.length} unique IDs`,
    status: hasDup ? "FAIL" : "PASS",
    severity: "Critical",
    explanation: hasDup
      ? "Duplicate component IDs found."
      : "All component IDs are unique.",
    action: hasDup ? "Rename duplicate devices." : "None",
  });

  const hasGnd = devices.some((d) =>
    Object.values(d.pins || {}).some((n) =>
      ["0", "GND", "VSS"].includes(String(n).toUpperCase()),
    ),
  );
  checks.push({
    name: "Ground Reference",
    expected: "At least one node connected to 0/GND",
    observed: hasGnd ? "Ground reference present" : "Missing ground",
    status: hasGnd ? "PASS" : "FAIL",
    severity: "Critical",
    explanation: hasGnd
      ? "Circuit references ground."
      : "No ground reference node found.",
    action: hasGnd ? "None" : "Connect reference node 0/GND.",
  });

  const hasPwr = devices.some((d) =>
    Object.values(d.pins || {}).some((n) =>
      ["VDD", "VCC", "VPWR"].includes(String(n).toUpperCase()),
    ),
  );
  checks.push({
    name: "Power Supply Net",
    expected: "VDD/VCC supply net present",
    observed: hasPwr ? "Supply net present" : "Not detected",
    status: hasPwr ? "PASS" : "WARN",
    severity: "Major",
    explanation: hasPwr
      ? "Supply net is connected."
      : "No explicit VDD/VCC net found (may be passive).",
    action: hasPwr ? "None" : "Verify supply connections if active circuit.",
  });

  return checks;
}

export default function ReportsPage({
  run,
  sim,
  spec,
  architecture,
  pdkReport = {},
  revision,
  revisions,
  onRevisionChange,
  metaLine,
  onBackToChat,
  onOpenArchitecture,
  onRunSimulation,
}) {
  const circuitName = spec.name || spec.circuit_type || "Circuit Design";
  const devices = architecture.devices || [];
  const tech = architecture.technology || "Generic Level 1";
  const isGeneric =
    tech.toLowerCase().includes("generic") ||
    tech.toLowerCase().includes("level 1");

  const validationChecks = runClientValidation(architecture);
  const backendChecks = (pdkReport.checks || []).map((c) => ({
    name: c.name,
    expected: c.expected,
    observed: String(c.actual),
    status: c.status,
    severity: c.status === "PASS" ? "Info" : "Major",
    explanation: c.evidence || "—",
    action: c.correction || "None",
  }));

  const allChecks = [...validationChecks, ...backendChecks];
  const passed = allChecks.filter((c) => c.status === "PASS").length;
  const failed = allChecks.filter((c) => c.status === "FAIL").length;
  const warnings = allChecks.filter((c) => c.status === "WARN").length;

  const revRows = (revisions || [revision]).map((r) => ({
    revision: r,
    simStatus:
      r === revision ? sim.result?.status || "No run" : "Open revision",
    verificationStatus:
      r === revision ? sim.result?.conclusion || "Pending" : "Open revision",
    timestamp: "—",
    changes: "Approved architecture revision",
  }));

  const physicalStatuses = [
    {
      name: "Schematic-Level Validation",
      status: failed === 0 ? "Passed" : "Failed",
    },
    { name: "Pre-Layout Simulation", status: sim.result?.status || "Pending" },
    {
      name: "PDK Model Validation",
      status: isGeneric
        ? "Generic (Unvalidated)"
        : pdkReport.status || "Pending",
    },
    { name: "Physical Layout Generation", status: "Not Implemented" },
    { name: "Design Rule Check (DRC)", status: "Not Implemented" },
    { name: "Layout Versus Schematic (LVS)", status: "Not Implemented" },
    { name: "Parasitic Extraction (PEX)", status: "Not Implemented" },
    { name: "Post-Layout Simulation", status: "Not Implemented" },
  ];

  return (
    <section className="ds-page" aria-label="Reports">
      <StudioHeader
        circuitName={circuitName}
        revision={revision}
        revisions={revisions}
        onRevisionChange={onRevisionChange}
        metaLine={metaLine}
        onBackToChat={onBackToChat}
        onOpenArchitecture={onOpenArchitecture}
        onRunSimulation={onRunSimulation}
      />

      <div className="ds-layout">
        <div className="ds-left">
          {sim.error && <p role="alert">{sim.error}</p>}
          {sim.history.length > 0 && (
            <label>
              Report for simulation
              <select
                value={sim.id}
                onChange={(e) => sim.select(e.target.value)}
              >
                {sim.history.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.status} · {r.id}
                  </option>
                ))}
              </select>
            </label>
          )}
          <RunResults sim={sim} />
          <button onClick={() => window.print()}>Print / Save PDF</button>

          {/* Verification Summary */}
          <section className="ds-section" aria-label="Verification Summary">
            <div className="ds-section-head">
              <h2 className="ds-section-title">Verification Summary</h2>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <span className="ds-badge">Total: {allChecks.length}</span>
                <span className="ds-badge ok">Passed: {passed}</span>
                <span className="ds-badge warn">Failed: {failed}</span>
                <span className="ds-badge">Warnings: {warnings}</span>
              </div>
            </div>
            <div className="ds-table-wrap">
              <table className="ds-table">
                <thead>
                  <tr>
                    <th>Check Name</th>
                    <th>Expected</th>
                    <th>Observed</th>
                    <th>Status</th>
                    <th>Severity</th>
                    <th>Recommended Action</th>
                  </tr>
                </thead>
                <tbody>
                  {allChecks.map((c, i) => (
                    <tr key={i}>
                      <td>
                        <strong>{c.name}</strong>
                      </td>
                      <td>{c.expected}</td>
                      <td>{c.observed}</td>
                      <td>
                        <span
                          className={`ds-badge ${c.status === "PASS" ? "ok" : c.status === "FAIL" ? "warn" : ""}`}
                        >
                          {c.status}
                        </span>
                      </td>
                      <td>{c.severity}</td>
                      <td>{c.action}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* PDK Verification */}
          <section className="ds-section" aria-label="PDK Verification">
            <div className="ds-section-head">
              <h2 className="ds-section-title">PDK Verification</h2>
              <span className={`ds-badge ${isGeneric ? "warn" : "ok"}`}>
                {isGeneric
                  ? "Generic Models · Not Foundry PDK Validated"
                  : tech}
              </span>
            </div>
            <div className="ds-targets-grid">
              <div className="ds-target-card">
                <span className="ds-target-label">Selected PDK / Tech</span>
                <span className="ds-target-val">{tech}</span>
              </div>
              <div className="ds-target-card">
                <span className="ds-target-label">Process Corner</span>
                <span className="ds-target-val">
                  {sim.result?.model?.corner || "No process corner recorded"}
                </span>
              </div>
              <div className="ds-target-card">
                <span className="ds-target-label">Temperature</span>
                <span className="ds-target-val">
                  {sim.result?.model?.temperature_C ??
                    architecture.temperature_C}{" "}
                  °C
                </span>
              </div>
              <div className="ds-target-card">
                <span className="ds-target-label">Foundry Signoff</span>
                <span className="ds-target-val">
                  {isGeneric ? "Not Validated" : "Pending"}
                </span>
              </div>
            </div>
          </section>

          {/* Pre-Layout Package Downloads */}
          <section className="ds-section" aria-label="Pre-layout Package">
            <div className="ds-section-head">
              <h2 className="ds-section-title">
                Pre-Layout Package (Rev {revision})
              </h2>
            </div>
            <div
              style={{
                padding: 16,
                display: "flex",
                flexWrap: "wrap",
                gap: 10,
              }}
            >
              <button
                type="button"
                onClick={() =>
                  downloadFile(
                    `design-report-rev-${revision}.json`,
                    JSON.stringify(
                      {
                        spec,
                        architecture,
                        simulation: sim.result,
                        checks: allChecks,
                      },
                      null,
                      2,
                    ),
                    "application/json",
                  )
                }
              >
                Design Report (JSON)
              </button>
              <button
                type="button"
                onClick={() =>
                  downloadFile(
                    `netlist-rev-${revision}.cir`,
                    architecture.netlist || "",
                  )
                }
              >
                SPICE Netlist (.cir)
              </button>
              <button
                type="button"
                onClick={() => {
                  const csv =
                    "ID,Model,Width,Length,Value,Nodes\n" +
                    devices
                      .map(
                        (d) =>
                          `${d.id},${d.model || ""},${d.width_m ?? ""},${d.length_m ?? ""},${d.value ?? ""},"${Object.values(d.pins || {}).join(" ")}"`,
                      )
                      .join("\n");
                  downloadFile(
                    `components-rev-${revision}.csv`,
                    csv,
                    "text/csv",
                  );
                }}
              >
                Components List (.csv)
              </button>
              <button
                type="button"
                onClick={() =>
                  downloadFile(
                    `verification-report-rev-${revision}.json`,
                    JSON.stringify(
                      { simulation: sim.result, checks: allChecks },
                      null,
                      2,
                    ),
                    "application/json",
                  )
                }
              >
                Verification Report (JSON)
              </button>
            </div>
          </section>

          {/* Physical Verification Status */}
          <section
            className="ds-section"
            aria-label="Physical Verification Status"
          >
            <div className="ds-section-head">
              <h2 className="ds-section-title">Physical Verification Status</h2>
            </div>
            <div className="ds-targets-grid">
              {physicalStatuses.map((s) => (
                <div key={s.name} className="ds-target-card">
                  <span className="ds-target-label">{s.name}</span>
                  <span className="ds-target-val" style={{ fontSize: 13 }}>
                    {s.status}
                  </span>
                </div>
              ))}
            </div>
          </section>

          <RevisionHistoryTable
            revisions={revRows}
            currentRevision={revision}
            onSelectRevision={onRevisionChange}
          />
        </div>

        <div className="ds-right">
          <StudioCopilot
            spec={spec}
            architecture={architecture}
            revision={revision}
            simulation={sim.result}
            onRunSimulation={onRunSimulation}
          />
        </div>
      </div>
    </section>
  );
}
