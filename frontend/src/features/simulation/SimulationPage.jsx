import { useState, useEffect } from "react";
import StudioHeader from "../design-studio/StudioHeader";
import StudioCopilot from "../design-studio/StudioCopilot";
import RunResults from "./RunResults";

export default function SimulationPage({
  sim,
  spec,
  architecture,
  revision,
  ...header
}) {
  const [cfg, setCfg] = useState({});
  const [analysis, setAnalysis] = useState("");
  const [corner, setCorner] = useState("");
  const [temperatures, setTemperatures] = useState("");
  const [validation, setValidation] = useState("");
  const selectedId = sim.result?.id;
  useEffect(() => {
    if (!selectedId) return;
    const { analyses, corner, ...saved } = sim.result.settings || {};
    setCfg(saved);
    setCorner(corner || "");
    setAnalysis(analyses?.length === 1 ? analyses[0] : "");
    setTemperatures("");
  }, [selectedId]);
  async function start() {
    const temps = temperatures.trim()
      ? temperatures.split(",").map((s) => Number(s.trim()))
      : [cfg.temperature_C];
    const corners = corner.trim()
      ? corner.split(",").map((s) => s.trim())
      : [null];
    if (
      temps.some(
        (t) => t != null && (!Number.isFinite(t) || t < -100 || t > 200),
      ) ||
      temps.length * corners.length > 20
    ) {
      setValidation(
        "Use temperatures between −100 and 200 °C and at most 20 conditions.",
      );
      return;
    }
    setValidation("");
    for (const t of temps)
      for (const c of corners)
        await sim.start({
          ...cfg,
          temperature_C: t,
          analyses: analysis ? [analysis] : [],
          corner: c,
        });
  }
  return (
    <section className="ds-page" aria-label="Simulation">
      <StudioHeader
        {...header}
        revision={revision}
        circuitName={spec.name || spec.circuit_type}
        onRunSimulation={start}
      />
      <div className="ds-layout">
        <div className="ds-left">
          <section className="ds-section" style={{ padding: 14 }}>
            <h2>Simulation configuration</h2>
            <label>
              Analysis{" "}
              <select
                value={analysis}
                onChange={(e) => setAnalysis(e.target.value)}
              >
                {Object.entries({
                  "": "Circuit verification plan",
                  tran: "Transient",
                  ac: "AC response",
                  op: "Operating point",
                  dc: "DC sweep",
                  noise: "Noise",
                }).map(([k, v]) => (
                  <option value={k} key={k}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
            <details>
              <summary>Testbench settings</summary>
              {Object.entries({
                temperature_C: "Temperature (°C)",
                start_s: "Transient start (s)",
                max_step_s: "Maximum time step (s)",
                step_s: "Transient step (s)",
                stop_s: "Transient stop (s)",
                startup_s: "Exclude startup (s)",
                start_Hz: "AC start (Hz)",
                stop_Hz: "AC stop (Hz)",
                points_per_decade:
                  "Sweep points (per decade / octave, or total for linear)",
              }).map(([k, label]) => (
                <label key={k}>
                  {label}
                  <input
                    type="number"
                    step="any"
                    placeholder="Revision default"
                    value={cfg[k] ?? ""}
                    onChange={(e) =>
                      setCfg((v) => {
                        const next = { ...v };
                        if (e.target.value === "") delete next[k];
                        else next[k] = Number(e.target.value);
                        return next;
                      })
                    }
                  />
                </label>
              ))}
              <label>
                AC sweep
                <select
                  value={cfg.sweep || "dec"}
                  onChange={(e) =>
                    setCfg((v) => ({ ...v, sweep: e.target.value }))
                  }
                >
                  <option value="dec">Decade</option>
                  <option value="oct">Octave</option>
                  <option value="lin">Linear</option>
                </select>
              </label>
              <label>
                Temperature sweep (°C, comma separated)
                <input
                  value={temperatures}
                  onChange={(e) => setTemperatures(e.target.value)}
                />
              </label>
              {architecture.technology === "SKY130A" && (
                <label>
                  Process corners (comma separated)
                  <input
                    value={corner}
                    onChange={(e) => setCorner(e.target.value)}
                    placeholder="Approved corner"
                  />
                </label>
              )}
            </details>
            <button disabled={sim.sending} onClick={start}>
              Run {sim.id ? "again" : "simulation"}
            </button>
            {sim.active && <button onClick={sim.cancel}>Cancel run</button>}
            {sim.history.length > 0 && (
              <label>
                Simulation history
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
            {validation && <p role="alert">{validation}</p>}
            {sim.error && <p role="alert">{sim.error}</p>}
          </section>
          <RunResults sim={sim} />
        </div>
        <div className="ds-right">
          <StudioCopilot
            spec={spec}
            architecture={architecture}
            revision={revision}
            simulation={sim.result}
            onRunSimulation={start}
          />
        </div>
      </div>
    </section>
  );
}
