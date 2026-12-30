import { useState, useMemo } from "react";

function getDeviceType(d) {
  const m = String(d.model || "").toLowerCase();
  if (m === "p" || m.includes("pmos") || m.includes("pfet")) return "PMOS";
  if (m === "n" || m.includes("nmos") || m.includes("nfet")) return "NMOS";
  if (d.id.startsWith("C")) return "Capacitor";
  if (d.id.startsWith("R")) return "Resistor";
  if (d.id.startsWith("V")) return "Voltage Source";
  if (d.id.startsWith("I")) return "Current Source";
  return d.type || "Device";
}

function fmtUm(val) {
  if (val == null) return "—";
  return `${Number((val * 1e6).toPrecision(6))} µm`;
}

export default function ComponentsTable({
  devices = [],
  selectedDevice,
  onSelectDevice,
  onLocateInSchematic,
}) {
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("ALL");
  const [sortKey, setSortKey] = useState("id");
  const [sortAsc, setSortAsc] = useState(true);

  const types = useMemo(() => {
    const s = new Set(devices.map(getDeviceType));
    return ["ALL", ...Array.from(s)];
  }, [devices]);

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    return devices
      .map((d) => ({
        ...d,
        _type: getDeviceType(d),
        _nodes: Object.values(d.pins || {}).join(", "),
      }))
      .filter((d) => (typeFilter === "ALL" ? true : d._type === typeFilter))
      .filter(
        (d) =>
          !q ||
          d.id.toLowerCase().includes(q) ||
          d._type.toLowerCase().includes(q) ||
          (d.model || "").toLowerCase().includes(q) ||
          d._nodes.toLowerCase().includes(q),
      )
      .sort((a, b) => {
        const av = String(a[sortKey] ?? "");
        const bv = String(b[sortKey] ?? "");
        return sortAsc ? av.localeCompare(bv, undefined, { numeric: true }) : bv.localeCompare(av, undefined, { numeric: true });
      });
  }, [devices, search, typeFilter, sortKey, sortAsc]);

  function toggleSort(key) {
    if (sortKey === key) setSortAsc(!sortAsc);
    else {
      setSortKey(key);
      setSortAsc(true);
    }
  }

  return (
    <div>
      <div className="ds-toolbar-inline">
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <input
            type="search"
            className="ds-search-input"
            placeholder="Search components or nodes..."
            aria-label="Search components"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <select
            aria-label="Filter by component type"
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            style={{ width: "auto", marginTop: 0, padding: "6px 10px", fontSize: 13 }}
          >
            {types.map((t) => (
              <option key={t} value={t}>
                {t === "ALL" ? "All Types" : t}
              </option>
            ))}
          </select>
        </div>
        <span className="ds-badge">
          {rows.length} of {devices.length} components
        </span>
      </div>

      <div className="ds-table-wrap">
        <table className="ds-table">
          <thead>
            <tr>
              <th onClick={() => toggleSort("id")}>Component ID</th>
              <th onClick={() => toggleSort("_type")}>Type</th>
              <th onClick={() => toggleSort("model")}>Model</th>
              <th>Width</th>
              <th>Length</th>
              <th>Value</th>
              <th>Connected Nodes</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((d) => (
              <tr
                key={d.id}
                className={selectedDevice === d.id ? "selected" : ""}
                onClick={() => onSelectDevice?.(d.id)}
              >
                <td><strong>{d.id}</strong></td>
                <td>{d._type}</td>
                <td>{d.model || "—"}</td>
                <td>{fmtUm(d.width_m)}</td>
                <td>{fmtUm(d.length_m)}</td>
                <td>{d.value || "—"}</td>
                <td>{d._nodes || "—"}</td>
                <td>
                  <button
                    type="button"
                    className="ds-icon-btn"
                    onClick={(e) => {
                      e.stopPropagation();
                      onSelectDevice?.(d.id);
                      onLocateInSchematic?.();
                    }}
                  >
                    Locate
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
