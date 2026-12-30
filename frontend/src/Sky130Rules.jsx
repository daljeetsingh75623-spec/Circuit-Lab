import { sky130 } from "./circuitMatches";

export default function Sky130Rules({ id, selected }) {
  const { profile, circuits } = sky130;
  const circuit = circuits[id];
  if (!circuit) return null;
  return (
    <details open={selected}>
      <summary>SKY130A candidate · Simulation pending</summary>
      <p>
        {profile.source_document} · pp. 1, {circuit.source_page} ·{" "}
        {profile.core_supply_v} V · {profile.temperature_c} °C · Proposed corner{" "}
        {profile.proposed_corner}
      </p>
      <p>{circuit.design_rules}</p>
      <table aria-label="SKY130 test criteria">
        <thead>
          <tr>
            <th>Test</th>
            <th>Measurement</th>
            <th>Target</th>
          </tr>
        </thead>
        <tbody>
          {circuit.criteria.map((test) => (
            <tr key={test.case_id}>
              <td>{test.case_id}</td>
              <td>{test.measurement}</td>
              <td>{test.criterion}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <details>
        <summary>Device mappings and stimulus</summary>
        <p>
          Terminal order is drain, gate, source, bulk. {profile.geometry_note}
        </p>
        <pre>{circuit.device_mapping_dgsb.join("\n")}</pre>
        <p>Original stimulus and analysis</p>
        <pre>{circuit.stimulus_and_analysis.join("\n")}</pre>
        <p>{profile.scope}</p>
      </details>
      <details>
        <summary>Model voltage ranges</summary>
        <p>{profile.voltage_scope}</p>
        {Object.entries(profile.model_ranges_v).map(([model, ranges]) => (
          <div key={model}>
            <b>{model}</b>
            <p>
              {Object.entries(ranges)
                .map(
                  ([key, [low, high]]) =>
                    key + " " + low + " to " + high + " V",
                )
                .join(" · ")}
            </p>
          </div>
        ))}
        <p>{profile.trace_check}</p>
        <p>{profile.example}</p>
      </details>
    </details>
  );
}
