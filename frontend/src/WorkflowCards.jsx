import { Component, useState, useEffect } from "react";
import { Header } from "./ui";
import { request } from "./api";

export class Boundary extends Component {
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state?.failed ? (
      <p role="alert">
        Unable to display this result.{" "}
        <button onClick={() => location.reload()}>Reload</button>
      </p>
    ) : (
      this.props.children
    );
  }
}
export function Details({ title, value, children, open }) {
  if (!children && value == null) return null;
  return (
    <details open={open}>
      <summary>{title}</summary>
      {children || (
        <pre>
          {typeof value === "string" ? value : JSON.stringify(value, null, 2)}
        </pre>
      )}
    </details>
  );
}
export function Tracker({ run }) {
  const done = run.stages.filter((s) =>
    ["COMPLETED", "SKIPPED"].includes(s.status),
  ).length;
  return (
    <section className="eaReview flowTracker" aria-label="Design workflow">
      <strong>
        Design workflow · {done}/4 complete · Rev {run.revision}
      </strong>
      <div className="flowGrid">
        {run.stages.map((s) => (
          <details key={s.id}>
            <summary>
              <span data-status={s.status}>
                {s.status === "COMPLETED" ? "✓ " : ""}
                {s.name}
              </span>
              <small>{s.status.replaceAll("_", " ").toLowerCase()}</small>
            </summary>
            <p>{s.operation}</p>
            {s.duration_ms != null && <small>{s.duration_ms} ms</small>}
            {s.validation.map((v, i) => (
              <p key={i}>
                {typeof v === "string" ? v : v.name + " · " + v.status}
              </p>
            ))}
          </details>
        ))}
      </div>
      {run.stages
        .filter((s) => s.status === "IN_PROGRESS")
        .map((s) => (
          <p key={s.id} role="status">
            {s.operation}{" "}
            {s.validation.length > 0 &&
              " · " + s.validation.length + " checks reported"}
          </p>
        ))}
    </section>
  );
}

function Diagram({ devices }) {
  // Named ports with identical labels denote a common net, including feedback.
  return (
    <div className="netGrid">
      {devices.map((d) => {
        const [a, b, c, e] = Object.values(d.pins);
        const mos = !!d.model;
        const p = d.model === "P" || d.model?.includes("pfet");
        const shape = {
          R: "M95 26V40l-7 5 14 9-14 9 14 9-7 5V94",
          C: "M95 26V56M77 56H113M77 64H113M95 64V94",
          I: "M95 26V41M95 79V94M95 46V72M89 66L95 72 101 66",
          V: "M95 26V41M95 79V94M90 52H100M95 47V57M90 68H100",
        };
        return (
          <svg
            key={d.id}
            viewBox="0 0 190 130"
            role="img"
            aria-label={d.id + " " + Object.entries(d.pins).join(" ")}
          >
            <g fill="none" stroke="currentColor" strokeWidth="1.7">
              {mos ? (
                <>
                  <path d="M100 26V42H83V78H100V94M77 42V78M43 60H69M83 60H135" />
                  {p ? (
                    <circle cx="73" cy="60" r="4" />
                  ) : (
                    <path d="M69 60H77" />
                  )}
                </>
              ) : (
                <>
                  {["I", "V"].includes(d.id[0]) && (
                    <circle cx="95" cy="60" r="19" />
                  )}
                  <path d={shape[d.id[0]]} />
                </>
              )}
            </g>
            <g fill="currentColor" fontSize="12" textAnchor="middle">
              <text x="98" y="20">
                {a}
              </text>
              <text x="98" y="108">
                {mos ? c : b}
              </text>
              {mos && (
                <>
                  <text x="24" y="64">
                    {b}
                  </text>
                  <text x="156" y="64">
                    {e}
                  </text>
                </>
              )}
              <text x="95" y="125" fill="var(--v)">
                {d.id} · {mos ? (p ? "PMOS" : "NMOS") : d.value.slice(0, 16)}
              </text>
            </g>
          </svg>
        );
      })}
    </div>
  );
}
export function Architecture({ a, studio }) {
  return (
    <>
      <h3>
        {a.topology} · {a.technology}
      </h3>
      <p>
        {a.supply_V != null && a.supply_V + " V · "}
        {a.reference || "New design"} · {a.devices.length} components
      </p>
      <p>{a.summary}</p>
      {a.warnings.map((x) => (
        <p key={x}>{x}</p>
      ))}
      <Details title="View Architecture" open={studio}>
        <p>{a.blocks.join(" → ")}</p>
        <small>
          Matching labels connect nets. MOS terminals clockwise from top are
          drain, bulk, source and gate.
        </small>
        <Diagram devices={a.devices} />
      </Details>
      <Details title="View Components">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Model or value</th>
              <th>W × L (µm)</th>
            </tr>
          </thead>
          <tbody>
            {a.devices.map((d) => (
              <tr key={d.id}>
                <td>{d.id}</td>
                <td>{d.model || d.value}</td>
                <td>
                  {d.model
                    ? Number((d.width_m * 1e6).toPrecision(10)) +
                      " × " +
                      Number((d.length_m * 1e6).toPrecision(10))
                    : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Details>
      <Details title="View Connectivity">
        <pre>{JSON.stringify(a.terminals, null, 2)}</pre>
        {a.devices.map((d) => (
          <p key={d.id}>
            {d.id} ·{" "}
            {Object.entries(d.pins)
              .map(([k, v]) => k + " = " + v)
              .join(" · ")}
          </p>
        ))}
      </Details>
      <Details title="View Proposed Netlist" value={a.netlist} />
      {a.technology === "SKY130A" && (
        <small>
          For standalone simulation, replace sky130.lib.spice in the .lib line
          with the absolute path to the installed library.
        </small>
      )}
      <Details
        title="Simulation plan and verification targets"
        value={{
          analysis: a.plan,
          targets: a.targets,
          reference_tests: a.tests,
        }}
      />
    </>
  );
}
export function Card({ message: m }) {
  const a = m.card;
  if (!a) return null;
  if (m.stage === 1)
    return (
      <Details title="Extracted specifications" open>
        <table>
          <thead>
            <tr>
              <th>Parameter</th>
              <th>Entered</th>
              <th>Normalized</th>
              <th>Source</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(a.parameters).map(([k, v]) => (
              <tr key={k}>
                <th>{k.replaceAll("_", " ")}</th>
                <td>{v.original}</td>
                <td>{String(v.value)}</td>
                <td>{v.source}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Details>
    );
  if (m.stage === 2)
    return a.map(
      ({ asset: r, score, matching, mismatching, reason, source }) => (
        <div className="eaBest" key={r.design_id}>
          <small>
            {score}% retrieval similarity · Electrical performance unverified
          </small>
          <h3>
            {r.design_id} · {r.design_name}
          </h3>
          <p>
            {r.pdk_name} · {source} · {reason}
          </p>
          <p>Matches · {matching.join(", ")}</p>
          {mismatching.length > 0 && (
            <p>Differences · {mismatching.join(", ")}</p>
          )}
          <Details
            title="View circuit details"
            value={r.functional_description || r.architecture}
          />
          <Details title="View Schematic" value={r.schematic} />
          <Details title="View Netlist" value={r.spice_netlist?.raw_text} />
          <Details
            title="View Components"
            value={r.components || r.reusable_blocks}
          />
          <Details title="View Design Rules" value={r.design_rules} />
          <Details
            title="View Test Cases"
            value={r.measurements_and_criteria}
          />
          <Details
            title="Reference simulation results"
            value={r.simulation || r.verification_evidence}
          />
        </div>
      ),
    );
  if (m.stage === 3)
    return (
      <Details title="View PDK Report">
        {a.checks.length ? (
          a.checks.map((c, i) => (
            <div key={i}>
              <strong>
                {c.status} · {c.name}
              </strong>
              <p>
                Expected {c.expected} · Observed {String(c.actual)} ·{" "}
                {c.evidence}
              </p>
              {c.status !== "PASS" && <p>{c.correction}</p>}
            </div>
          ))
        ) : (
          <p>{a.summary}</p>
        )}
      </Details>
    );
  if (m.stage === 4) return <Architecture a={a} />;
  return null;
}

export function ApprovedStudio({ id }) {
  const [run, setRun] = useState(null),
    [error, setError] = useState("");
  useEffect(() => {
    request("/workflows/" + encodeURIComponent(id))
      .then((r) => {
        if (!r.approved_at) throw Error("Engineer approval required.");
        setRun(r);
      })
      .catch((e) => setError(e.message));
  }, [id]);
  function go(page) {
    if (page === "More") location.assign("chat.html");
    else if (page === "Home") location.assign("./");
    else if (page === "Projects") location.assign("./#projects");
    else document.getElementById(page)?.scrollIntoView({ behavior: "smooth" });
  }
  return (
    <>
      <Header page="Design Studio" go={go} />
      <main id="app">
        <button
          onClick={() =>
            location.assign("chat.html?conversation=" + run.conversation_id)
          }
          disabled={!run}
        >
          Back to chat
        </button>
        {error ? (
          <p role="alert">{error}</p>
        ) : !run ? (
          <p>Loading approved revision…</p>
        ) : (
          <section className="eaReview" id="Design Studio">
            <small>
              Approved revision {run.revision} · Project {run.project_id}
            </small>
            <h1>{run.spec.name || run.spec.circuit_type}</h1>
            <Architecture a={run.stages[3].output} studio />
            <h2 id="Simulation">Simulation</h2>
            <p>Proposed testbench · No performance results for this revision</p>
            <a
              download={"revision-" + run.revision + ".cir"}
              href={
                "data:text/plain;charset=utf-8," +
                encodeURIComponent(run.stages[3].output.netlist)
              }
            >
              Download SPICE deck
            </a>
            <h2 id="Reports">Reports</h2>
            <Card message={{ stage: 3, card: run.stages[2].output }} />
          </section>
        )}
      </main>
    </>
  );
}
