import { useState, useMemo, useRef } from "react";

function deriveBlocks(spec = {}, architecture = {}) {
  const devices = architecture.devices || [];
  const ct = (spec.circuit_type || "").toLowerCase();

  if (ct.includes("ring") || ct.includes("osc")) {
    const pmos = devices.filter((d) => String(d.model || "").toLowerCase().startsWith("p"));
    const nmos = devices.filter((d) => String(d.model || "").toLowerCase().startsWith("n"));
    const caps = devices.filter((d) => d.id.startsWith("C"));
    const blocks = pmos.map((pm, idx) => {
      const nm = nmos[idx];
      const cap = caps[idx];
      const outNode = Object.values(pm.pins || {})[0] || `n${idx + 1}`;
      const inNode = Object.values(pm.pins || {})[1] || (idx === 0 ? `n${pmos.length}` : `n${idx}`);
      const comps = [pm.id, nm?.id, cap?.id].filter(Boolean);
      return {
        id: `B${idx + 1}`,
        name: `Inverter Stage ${idx + 1}`,
        role: "CMOS inverting gain & delay stage",
        components: comps,
        inputs: [inNode],
        outputs: [outNode],
        power: ["VDD", "GND"],
        explanation: `Inverts ${inNode} to ${outNode} with capacitive load ${cap?.id || "parasitic"}.`,
      };
    });
    if (blocks.length) return blocks;
  }

  if (ct.includes("op") || ct.includes("amp")) {
    return [
      {
        id: "B1",
        name: "Differential Input Stage",
        role: "Transconductance input pair",
        components: devices.slice(0, 2).map((d) => d.id),
        inputs: ["VIN+", "VIN-"],
        outputs: ["n1"],
        power: ["VDD", "GND"],
        explanation: "Converts differential input voltage into differential current.",
      },
      {
        id: "B2",
        name: "Active Load & Bias",
        role: "Current mirror load & tail bias",
        components: devices.slice(2, 5).map((d) => d.id),
        inputs: ["n1"],
        outputs: ["n2"],
        power: ["VDD", "GND"],
        explanation: "Provides high output impedance and DC biasing.",
      },
      {
        id: "B3",
        name: "Second Gain Stage & Compensation",
        role: "Common-source gain + Miller C_c",
        components: devices.slice(5).map((d) => d.id),
        inputs: ["n2"],
        outputs: ["VOUT"],
        power: ["VDD", "GND"],
        explanation: "Boosts open-loop DC gain and stabilizes phase margin.",
      },
    ];
  }

  // Generic connectivity-based grouping
  return [
    {
      id: "B1",
      name: "Core Circuit Network",
      role: "Primary signal & bias network",
      components: devices.map((d) => d.id),
      inputs: ["IN"],
      outputs: ["OUT"],
      power: ["VDD", "GND"],
      explanation: "Connectivity-derived functional group from approved netlist.",
    },
  ];
}

export default function ArchitectureDrawer({
  open,
  onClose,
  spec = {},
  architecture = {},
  revision = 1,
}) {
  const [selectedBlockId, setSelectedBlockId] = useState(null);
  const [zoom, setZoom] = useState(1);
  const [fullscreen, setFullscreen] = useState(false);
  const svgRef = useRef(null);

  const devices = architecture.devices || [];
  const mosCount = devices.filter((d) => ["p", "n"].includes(String(d.model || "").toLowerCase()[0])).length;
  const sourceCount = devices.filter((d) => d.id.startsWith("V") || d.id.startsWith("I")).length;
  const passiveCount = devices.length - mosCount - sourceCount;

  const blocks = useMemo(() => deriveBlocks(spec, architecture), [spec, architecture]);
  const selectedBlock = blocks.find((b) => b.id === selectedBlockId) || blocks[0];

  if (!open) return null;

  function downloadDiagram() {
    if (!svgRef.current) return;
    const str = new XMLSerializer().serializeToString(svgRef.current);
    const blob = new Blob([str], { type: "image/svg+xml" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `architecture-rev-${revision}.svg`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Circuit Architecture Workspace"
      style={{
        position: "fixed",
        inset: fullscreen ? 0 : "36px 5vw",
        maxHeight: fullscreen ? "100vh" : "calc(100vh - 72px)",
        zIndex: 1100,
        background: "var(--panel)",
        border: "1px solid var(--edge)",
        borderRadius: fullscreen ? 0 : 10,
        display: "flex",
        flexDirection: "column",
        overflow: "hidden",
        boxShadow: "0 24px 80px rgba(0,0,0,0.75)",
      }}
    >
      {/* Header */}
      <div className="ds-section-head" style={{ padding: "12px 18px" }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 18 }}>
            Circuit Architecture · {spec.name || spec.circuit_type || "Design"} (Rev {revision})
          </h2>
          <div className="muted" style={{ fontSize: 12, marginTop: 2 }}>
            {architecture.technology || "Generic PDK"} · {blocks.length} Functional Blocks · {mosCount} MOSFETs · {passiveCount} Passives · {sourceCount} Sources · {devices.length} Total
          </div>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button type="button" className="ds-icon-btn" onClick={downloadDiagram}>Download SVG</button>
          <button type="button" className="ds-icon-btn" onClick={() => setFullscreen((f) => !f)}>
            {fullscreen ? "Exit Fullscreen" : "Fullscreen"}
          </button>
          <button type="button" className="primary" onClick={onClose}>Close</button>
        </div>
      </div>

      {/* Body: Canvas + Inspector */}
      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 2.2fr) minmax(280px, 1fr)", flex: 1, minHeight: 0, overflow: "auto" }}>
        <div style={{ overflowY: "auto", minHeight: 0, padding: 16, display: "flex", flexDirection: "column", gap: 16 }}>
          {/* Interactive Block Diagram */}
          <div className="ds-section" style={{ padding: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
              <strong>Functional Block Diagram</strong>
              <div style={{ display: "flex", gap: 6 }}>
                <button type="button" className="ds-icon-btn" onClick={() => setZoom((z) => Math.min(2, z + 0.15))}>+</button>
                <button type="button" className="ds-icon-btn" onClick={() => setZoom((z) => Math.max(0.6, z - 0.15))}>−</button>
                <button type="button" className="ds-icon-btn" onClick={() => setZoom(1)}>Reset</button>
              </div>
            </div>
            <div style={{ background: "var(--bg)", borderRadius: 6, overflow: "auto", padding: 10 }}>
              <svg
                ref={svgRef}
                viewBox={`0 0 ${Math.max(700, blocks.length * 180 + 80)} 220`}
                style={{ width: "100%", height: 220, transform: `scale(${zoom})`, transformOrigin: "left center" }}
              >
                {blocks.map((b, i) => {
                  const x = 40 + i * 180;
                  const y = 70;
                  const active = selectedBlock?.id === b.id;
                  return (
                    <g
                      key={b.id}
                      style={{ cursor: "pointer" }}
                      onClick={() => setSelectedBlockId(b.id)}
                    >
                      <rect
                        x={x}
                        y={y}
                        width="140"
                        height="76"
                        rx="6"
                        fill={active ? "#1e3250" : "#121820"}
                        stroke={active ? "#54d9b1" : "#589eff"}
                        strokeWidth={active ? 2.4 : 1.6}
                      />
                      <text x={x + 70} y={y + 28} textAnchor="middle" fill="#f0f4fa" fontSize="12" fontWeight="600">
                        {b.name}
                      </text>
                      <text x={x + 70} y={y + 48} textAnchor="middle" fill="#a4b1c3" fontSize="10" fontFamily="var(--mono)">
                        {b.components.slice(0, 3).join(", ")}
                      </text>
                      {i < blocks.length - 1 && (
                        <path d={`M ${x + 140} ${y + 38} H ${x + 180}`} stroke="#589eff" strokeWidth="2" markerEnd="url(#arrow)" />
                      )}
                    </g>
                  );
                })}
              </svg>
            </div>
          </div>

          {/* Functional Block Breakdown Table */}
          <div className="ds-section">
            <div className="ds-section-head">
              <h3 className="ds-section-title">Functional Block Breakdown</h3>
            </div>
            <div className="ds-table-wrap">
              <table className="ds-table">
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Block Name</th>
                    <th>Components</th>
                    <th>Inputs</th>
                    <th>Outputs</th>
                  </tr>
                </thead>
                <tbody>
                  {blocks.map((b) => (
                    <tr
                      key={b.id}
                      className={selectedBlock?.id === b.id ? "selected" : ""}
                      onClick={() => setSelectedBlockId(b.id)}
                      style={{ cursor: "pointer" }}
                    >
                      <td><strong>{b.id}</strong></td>
                      <td>{b.name}</td>
                      <td>{b.components.join(", ")}</td>
                      <td>{b.inputs.join(", ")}</td>
                      <td>{b.outputs.join(", ")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Simulation Strategy */}
          {architecture.plan && (
            <details className="ds-section" style={{ padding: 12 }}>
              <summary style={{ cursor: "pointer", fontWeight: 600 }}>Simulation Strategy & SPICE Directives</summary>
              <pre style={{ marginTop: 10, fontSize: 12, overflow: "auto", maxHeight: 180 }}>
                {typeof architecture.plan === "string"
                  ? architecture.plan
                  : JSON.stringify(architecture.plan, null, 2)}
              </pre>
            </details>
          )}
        </div>

        {/* Right-side Functional Block Inspector */}
        <aside style={{ borderLeft: "1px solid var(--edge)", padding: 16, overflowY: "auto", background: "var(--bg)" }}>
          <h3 style={{ marginTop: 0 }}>Block Inspector</h3>
          {selectedBlock ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 12, fontSize: 13 }}>
              <div className="ds-target-card">
                <span className="ds-target-label">Block Name</span>
                <strong>{selectedBlock.name}</strong>
              </div>
              <div className="ds-target-card">
                <span className="ds-target-label">Functionality</span>
                <span>{selectedBlock.role}</span>
              </div>
              <div className="ds-target-card">
                <span className="ds-target-label">Components</span>
                <span style={{ fontFamily: "var(--mono)" }}>{selectedBlock.components.join(", ") || "—"}</span>
              </div>
              <div className="ds-target-card">
                <span className="ds-target-label">Signal I/O</span>
                <span style={{ fontFamily: "var(--mono)" }}>
                  In: {selectedBlock.inputs.join(", ")} → Out: {selectedBlock.outputs.join(", ")}
                </span>
              </div>
              <div className="ds-target-card">
                <span className="ds-target-label">Engineering Explanation</span>
                <span className="muted">{selectedBlock.explanation}</span>
              </div>
            </div>
          ) : (
            <p className="muted">Select a functional block to inspect its components and connections.</p>
          )}
        </aside>
      </div>
    </div>
  );
}
