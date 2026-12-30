import { referenceById } from "./circuitMatches";

import Sky130Rules from "./Sky130Rules";

function Match({ match, first }) {
  const asset = referenceById(match.design_id);
  const selected = asset && match.pdk_name === "SKY130A";
  return (
    <details>
      <summary>
        {first
          ? "View circuit details"
          : (asset ? match.design_id + " · " : "") + match.design_name}
        {match.similarity_score < 1 &&
          " · " + Math.round(match.similarity_score * 100) + "% similarity"}
      </summary>
      <p>
        {[match.circuit_type, match.pdk_name, match.supply_voltage]
          .filter(Boolean)
          .join(" · ")}
      </p>
      {asset && <Sky130Rules id={match.design_id} selected={selected} />}
      {!selected && (
        <>
          {asset?.functional_description && (
            <p>{asset.functional_description}</p>
          )}
          {match.reusable_blocks?.length > 0 && (
            <p>Reusable blocks include {match.reusable_blocks.join(", ")}.</p>
          )}
          {[...match.required_modifications, ...match.compatibility_gaps].map(
            (text, i) => (
              <p key={i}>{text}</p>
            ),
          )}
          {asset?.components?.length > 0 && (
            <table>
              <thead>
                <tr>
                  <th>Device</th>
                  <th>Type</th>
                  <th>Connections</th>
                </tr>
              </thead>
              <tbody>
                {asset.components.map((c) => (
                  <tr key={c.ref_des}>
                    <td>{c.ref_des}</td>
                    <td>{c.model || c.component_type}</td>
                    <td>
                      {Object.entries(c.pins)
                        .map(([pin, net]) => pin + "=" + net)
                        .join(", ")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {asset?.spice_netlist?.raw_text && (
            <details>
              <summary>
                {match.design_id} · {asset.design_name} · Level 1 SPICE netlist
              </summary>
              <pre>{asset.spice_netlist.raw_text}</pre>
            </details>
          )}
        </>
      )}
    </details>
  );
}

export function Matches({ ip, req, local }) {
  const best = ip.matches[0];
  const ref = best && referenceById(best.design_id);
  return (
    <section className="eaReview">
      <strong>Similar circuits</strong>
      {ip.matches.length === 0 ? (
        <p>No matching circuits found{local ? " in the local library" : ""}.</p>
      ) : (
        <>
          <div className="eaBest">
            <small>Closest match</small>
            <h3>
              {ref
                ? best.design_id + " · " + ref.design_name
                : best.design_name}
            </h3>
            <p>
              {[best.circuit_type, best.supply_voltage, best.pdk_name]
                .filter(Boolean)
                .join(" · ")}
            </p>
            {ref && req?.raw_prompt?.toUpperCase().includes(best.design_id) && (
              <p>Your prompt references {best.design_id}.</p>
            )}
            {best.supply_voltage && req?.supply_voltage && (
              <p>
                {best.supply_voltage === req.supply_voltage
                  ? "The supply voltage matches your brief."
                  : "Your brief specifies " + req.supply_voltage + "."}
              </p>
            )}
          </div>
          {ip.matches.map((match, i) => (
            <Match first={i === 0} key={match.design_id} match={match} />
          ))}
        </>
      )}
    </section>
  );
}

export function DesignReview({ thread, busy, check, advance }) {
  const { req, arch, compatible, complete, local, ip } = thread;
  const pdk = req.pdk_validation;
  if (local)
    return (
      <section className="eaReview">
        <p>
          Local results include bundled references and saved Studio designs.
          Check the backend for additional projects and PDK validation.
        </p>
        <button disabled={busy} onClick={advance}>
          Check draft with backend
        </button>
      </section>
    );
  if (!ip || complete == null)
    return (
      <button disabled={busy} onClick={advance}>
        Check saved design
      </button>
    );
  if (!complete) return null;
  if (!compatible)
    return (
      <section className="eaReview">
        <strong>Check PDK compatibility</strong>
        <p>
          Your design uses {req.supply_voltage}. Enter the process name, nominal
          supply and I/O limit from your PDK documentation.
          {/level\s*=\s*1\b/i.test(req.raw_prompt) &&
            " The Level 1 SPICE models in your brief do not specify process voltage limits."}
        </p>
        {pdk?.warnings?.map((w) => (
          <p key={w}>{w}</p>
        ))}
        {pdk?.pdk_name && pdk.questions?.map((q) => <p key={q}>{q}</p>)}
        <form
          className="eaLimits"
          onSubmit={(e) => {
            e.preventDefault();
            const data = new FormData(e.currentTarget);
            check({
              name: data.get("pdk").trim(),
              nominal_vdd_v: Number(data.get("nominal")),
              io_vdd_v: Number(data.get("io")),
            });
          }}
        >
          <label>
            PDK name
            <input
              required
              pattern=".*\S.*"
              name="pdk"
              defaultValue={req.pdk_name || ""}
            />
          </label>
          <label>
            Nominal VDD (V)
            <input
              type="number"
              name="nominal"
              step="any"
              min="0.001"
              required
            />
          </label>
          <label>
            I/O limit (V)
            <input type="number" name="io" step="any" min="0.001" required />
          </label>
          <button disabled={busy}>Check compatibility</button>
        </form>
      </section>
    );
  return (
    <section className="eaReview">
      <p>
        {req.pdk_name} · Voltage check passed against{" "}
        {pdk.metadata_source === "user_supplied"
          ? "your supplied limits"
          : pdk.metadata_source}
        .
      </p>
      {arch && (
        <>
          <strong>{arch.recommended_topology}</strong>
          <p>{arch.topology_rationale}</p>
          {arch.blocks.map((b) => (
            <p key={b.id}>
              <b>{b.name}</b> · {b.role}
            </p>
          ))}
        </>
      )}
      <button className="primary" disabled={busy} onClick={advance}>
        {busy
          ? "Working…"
          : arch?.approved
            ? "Open Design Studio"
            : arch
              ? "Approve architecture and open Design Studio"
              : req.approved
                ? "Generate architecture"
                : "Confirm requirements and generate architecture"}
      </button>
    </section>
  );
}
