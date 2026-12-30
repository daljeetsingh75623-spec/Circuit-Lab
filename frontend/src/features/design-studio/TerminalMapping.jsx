export default function TerminalMapping({
  devices = [],
  search = "",
  selectedDevice,
  onSelectDevice,
}) {
  const q = search.trim().toLowerCase();
  const filtered = devices.filter(
    (d) =>
      !q ||
      d.id.toLowerCase().includes(q) ||
      Object.values(d.pins || {}).some((v) => String(v).toLowerCase().includes(q)),
  );

  return (
    <div className="ds-table-wrap">
      <table className="ds-table">
        <thead>
          <tr>
            <th>Device ID</th>
            <th>Type</th>
            <th>Drain / Pin 1</th>
            <th>Gate / Pin 2</th>
            <th>Source / Pin 3</th>
            <th>Bulk / Pin 4</th>
          </tr>
        </thead>
        <tbody>
          {filtered.map((d) => {
            const pins = d.pins || {};
            const vals = Object.values(pins);
            const drain = pins.D ?? pins.d ?? vals[0] ?? "—";
            const gate = pins.G ?? pins.g ?? vals[1] ?? "—";
            const source = pins.S ?? pins.s ?? vals[2] ?? "—";
            const bulk = pins.B ?? pins.b ?? vals[3] ?? "—";
            return (
              <tr
                key={d.id}
                className={selectedDevice === d.id ? "selected" : ""}
                onClick={() => onSelectDevice?.(d.id)}
              >
                <td><strong>{d.id}</strong></td>
                <td>{d.model || d.type || "Device"}</td>
                <td>{drain}</td>
                <td>{gate}</td>
                <td>{source}</td>
                <td>{bulk}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
