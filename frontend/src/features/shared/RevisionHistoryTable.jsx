export default function RevisionHistoryTable({
  revisions = [],
  currentRevision,
  onSelectRevision,
}) {
  return (
    <section className="ds-section" aria-label="Revision History">
      <div className="ds-section-head">
        <h2 className="ds-section-title">Revision History</h2>
        <span className="ds-badge">{revisions.length} revision(s)</span>
      </div>
      <div className="ds-table-wrap">
        <table className="ds-table">
          <thead>
            <tr>
              <th>Rev</th>
              <th>Simulation Status</th>
              <th>Verification</th>
              <th>Timestamp</th>
              <th>Changes</th>
            </tr>
          </thead>
          <tbody>
            {revisions.map((r) => (
              <tr
                key={r.revision}
                className={r.revision === currentRevision ? "selected" : ""}
                onClick={() => onSelectRevision?.(r.revision)}
                style={{ cursor: onSelectRevision ? "pointer" : "default" }}
              >
                <td><strong>Rev {r.revision}</strong></td>
                <td>
                  <span
                    className={`ds-badge ${
                      r.simStatus === "Completed"
                        ? "ok"
                        : r.simStatus === "Failed"
                          ? "warn"
                          : ""
                    }`}
                  >
                    {r.simStatus || "Not Simulated"}
                  </span>
                </td>
                <td>{r.verificationStatus || "Pending"}</td>
                <td>{r.timestamp || "—"}</td>
                <td>{r.changes || "Initial approved revision"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
