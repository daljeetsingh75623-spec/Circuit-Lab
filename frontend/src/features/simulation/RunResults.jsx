import { useState } from "react";
import WaveformViewer from "../shared/WaveformViewer";
import { API_BASE_URL } from "../../api";

export default function RunResults({ sim }) {
  const [iterations, setIterations] = useState(1);
  const r = sim.result;
  if (!r) return null;
  return (
    <>
      <section className="ds-section" style={{ padding: 14 }}>
        <h3>Run {r.id}</h3>
        <p>
          Revision {r.revision} · {r.status} ·{" "}
          {r.model?.mode || "Checking models"} {r.model?.corner}{" "}
          {r.model && r.model.temperature_C + " °C"}{" "}
          {r.duration_s != null && " · " + r.duration_s.toPrecision(3) + " s"}
        </p>
        {r.model?.mode.includes("Generic") && (
          <p>Preliminary electrical simulation using generic models.</p>
        )}
        <p>
          {r.ngspice_version} {r.model?.library}
        </p>
        {r.error && <p role="alert">{r.error}</p>}
        {(r.warnings || []).map((w, i) => (
          <p key={i}>{w}</p>
        ))}
        {(r.artifacts || []).map((a) => (
          <p key={a.directory}>
            <code>{a.directives.join("  ")}</code>
            {" · "}
            {[
              "circuit.cir",
              "simulation.log",
              ...(r.status === "COMPLETED"
                ? ["simulation.raw", "waveforms.csv"]
                : []),
            ].map((file) => (
              <span key={file}>
                {" "}
                <a
                  href={
                    API_BASE_URL +
                    "/simulations/" +
                    r.id +
                    "/artifacts/" +
                    a.directory +
                    "/" +
                    file
                  }
                >
                  {file}
                </a>{" "}
              </span>
            ))}
          </p>
        ))}
      </section>
      {r.metrics && (
        <section className="ds-section" style={{ padding: 14 }}>
          <h3>Measured performance</h3>
          <table className="ds-table">
            <tbody>
              {Object.entries(r.metrics).map(([name, value]) => (
                <tr key={name}>
                  <th>{name.replaceAll("_", " ")}</th>
                  <td>{Number(value.toPrecision(7))}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <h3>Electrical verification · {r.conclusion}</h3>
          <table className="ds-table">
            <thead>
              <tr>
                <th>Requirement</th>
                <th>Target</th>
                <th>Measured</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {r.verification.map((v) => (
                <tr key={v.parameter}>
                  <td>
                    {v.test_id && v.test_id !== v.parameter
                      ? v.test_id + " · "
                      : ""}
                    {v.parameter}
                  </td>
                  <td>
                    {v.operator}{" "}
                    {Array.isArray(v.target)
                      ? v.target.join(" – ")
                      : (v.target ?? "Unspecified")}{" "}
                    {v.unit}{" "}
                    {v.tolerance_percent != null &&
                      " ±" + v.tolerance_percent + "%"}
                  </td>
                  <td>
                    {v.measured?.toPrecision(7) ?? "Unavailable"} {v.unit}
                  </td>
                  <td>{v.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {Object.keys(r.operating_point || {}).length > 0 && (
            <details>
              <summary>Operating point</summary>
              <pre>{JSON.stringify(r.operating_point, null, 2)}</pre>
            </details>
          )}
        </section>
      )}
      {r.proposal && (
        <section className="ds-section" style={{ padding: 14 }}>
          <h3>Proposed revision</h3>
          <p>
            {r.proposal.change} {r.proposal.reason}
          </p>
          {!r.optimization && (
            <>
              <label>
                Maximum optimization iterations
                <input
                  type="number"
                  min="1"
                  max="5"
                  value={iterations}
                  onChange={(e) => setIterations(Number(e.target.value))}
                />
              </label>
              <button onClick={() => sim.optimize(iterations)}>
                Approve changes and rerun
              </button>
            </>
          )}
          {r.optimization && (
            <>
              <p>
                {r.optimization.status} {r.optimization.message}
              </p>
              {r.optimization.comparisons?.map((c) => (
                <details key={c.simulation_id}>
                  <summary>
                    {c.change} · {c.conclusion || c.status}
                  </summary>
                  <a href={"?approved=" + c.revision_id + "#simulation"}>
                    Open revision
                  </a>
                  <pre>
                    {JSON.stringify(
                      { before: c.before, after: c.after },
                      null,
                      2,
                    )}
                  </pre>
                </details>
              ))}
            </>
          )}
        </section>
      )}
      {r.waveforms?.map((g) => (
        <WaveformViewer key={r.id + g.title} {...g} />
      ))}
      {sim.logs && (
        <details className="ds-section" style={{ padding: 14 }}>
          <summary>Ngspice execution logs</summary>
          <pre style={{ maxHeight: 300, overflow: "auto" }}>{sim.logs}</pre>
        </details>
      )}
    </>
  );
}
