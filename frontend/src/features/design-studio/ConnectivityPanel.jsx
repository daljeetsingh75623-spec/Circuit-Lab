import { useState, useMemo } from "react";
import TerminalMapping from "./TerminalMapping";

function inferNodeType(node) {
  const n = String(node).toUpperCase();
  if (n === "VDD" || n === "VCC" || n === "VPWR") return "Power";
  if (n === "0" || n === "GND" || n === "VSS" || n === "VGND") return "Ground";
  return "Signal";
}

export default function ConnectivityPanel({
  devices = [],
  selectedNode,
  selectedDevice,
  onSelectNode,
  onSelectDevice,
}) {
  const [view, setView] = useState("nodes");
  const [search, setSearch] = useState("");
  const [expanded, setExpanded] = useState(false);

  const nodeRows = useMemo(() => {
    const map = new Map();
    for (const d of devices) {
      for (const [term, net] of Object.entries(d.pins || {})) {
        const key = String(net);
        if (!map.has(key)) map.set(key, []);
        map.get(key).push(`${d.id}.${term}`);
      }
    }
    const q = search.trim().toLowerCase();
    return Array.from(map.entries())
      .map(([node, terminals]) => ({
        node,
        terminals,
        type: inferNodeType(node),
      }))
      .filter(
        (r) =>
          !q ||
          r.node.toLowerCase().includes(q) ||
          r.terminals.some((t) => t.toLowerCase().includes(q)),
      );
  }, [devices, search]);

  return (
    <section
      className={`ds-section ${expanded ? "ds-fullscreen" : ""}`}
      aria-label="Connectivity"
    >
      <div className="ds-section-head">
        <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <h2 className="ds-section-title">Connectivity</h2>
          <div className="ds-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={view === "nodes"}
              className={`ds-tab ${view === "nodes" ? "active" : ""}`}
              onClick={() => setView("nodes")}
            >
              Node Connectivity
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={view === "terminals"}
              className={`ds-tab ${view === "terminals" ? "active" : ""}`}
              onClick={() => setView("terminals")}
            >
              Terminal Mapping
            </button>
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <input
            type="search"
            className="ds-search-input"
            placeholder="Filter nodes or devices..."
            aria-label="Filter connectivity"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <button
            type="button"
            className="ds-icon-btn"
            onClick={() => setExpanded((v) => !v)}
          >
            {expanded ? "Collapse" : "Expand"}
          </button>
        </div>
      </div>

      {view === "nodes" ? (
        <div className="ds-table-wrap">
          <table className="ds-table">
            <thead>
              <tr>
                <th>Node</th>
                <th>Connected Terminals</th>
                <th>Type</th>
              </tr>
            </thead>
            <tbody>
              {nodeRows.map((r) => (
                <tr
                  key={r.node}
                  className={selectedNode === r.node ? "selected" : ""}
                  onClick={() => onSelectNode?.(r.node)}
                >
                  <td><strong>{r.node}</strong></td>
                  <td>{r.terminals.join(", ")}</td>
                  <td>
                    <span className="ds-badge">{r.type}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <TerminalMapping
          devices={devices}
          search={search}
          selectedDevice={selectedDevice}
          onSelectDevice={onSelectDevice}
        />
      )}
    </section>
  );
}
