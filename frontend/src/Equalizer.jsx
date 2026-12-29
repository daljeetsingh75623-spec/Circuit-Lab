import { Button } from "./ui";
import { eqFields, eqTestPlan, download } from "./design";
function Architecture() {
  return (
    <div className="card">
      <div className="row">
        <h2>Proposed architecture</h2>
        <small>Functional view</small>
      </div>
      <div className="eqDiagram in">
        <svg
          viewBox="0 0 720 350"
          role="img"
          aria-label="Differential PMOS stage, degeneration network, output loads and common-mode feedback"
        >
          <defs>
            <marker
              id="arr"
              markerWidth="7"
              markerHeight="7"
              refX="6"
              refY="3"
              orient="auto"
            >
              <path d="M0 0L6 3 0 6Z" fill="var(--wire)" />
            </marker>
          </defs>
          <g
            fill="none"
            stroke="var(--wire)"
            strokeWidth="2"
            markerEnd="url(#arr)"
          >
            <path d="M18 165H138" />
            <path d="M334 165H416" />
            <path d="M592 165H697" />
            <path d="M236 96V130" />
            <path d="M415 61H334" />
            <path d="M690 61H592" />
            <path d="M638 165V284H592" />
            <path d="M416 284H236V202" />
            <path d="M504 343V320" />
          </g>
          {[
            [138, 26, 196, "Source degeneration", "Rdeg ∥ switched Cdeg"],
            [416, 26, 176, "Transmission gate", "eqON / eqON̅"],
            [138, 130, 196, "PMOS input pair", "Differential stage"],
            [416, 130, 176, "Resistive loads", "RL+ and RL−"],
            [416, 249, 176, "CMFB OTA", "Sense average output"],
          ].map(([x, y, w, a, b]) => (
            <g key={a}>
              <rect
                x={x}
                y={y}
                width={w}
                height="70"
                rx="14"
                stroke="var(--wire)"
                fill="var(--bg)"
              />
              <text x={x + w / 2} y={y + 29} fontWeight="bold">
                {a}
              </text>
              <text x={x + w / 2} y={y + 51} fill="var(--sub)">
                {b}
              </text>
            </g>
          ))}
          <text x="70" y="152">
            VIN±
          </text>
          <text x="650" y="152">
            VOUT±
          </text>
          <text x="649" y="48">
            eqON
          </text>
          <text x="320" y="272">
            Bias control
          </text>
          <text x="551" y="342">
            vCM
          </text>
        </svg>
      </div>
      <p className="muted">
        The transmission gate switches the degeneration capacitance for peaking.
        The CMFB OTA adjusts the bias to bring the average output voltage toward
        vCM.
      </p>
    </div>
  );
}
export default function Equalizer({ p, page, go }) {
  const test = page === "Simulation",
    plan = eqTestPlan(p);
  function edit() {
    if (p.designId) sessionStorage.circuitLabDesignId = p.designId;
    else sessionStorage.viraThread = JSON.stringify([p.brief]);
    sessionStorage.removeItem("viraDraft");
    location.assign("chat.html");
  }
  return (
    <>
      <div className="row intro">
        <div>
          <h1>Differential CTLE</h1>
          <small>
            {p.requirements?.pdk_name || p.eq.process || "PDK pending"} ·
            Architecture preview
          </small>
        </div>
        <Button icon="chat" onClick={edit}>
          Refine in chat
        </Button>
      </div>
      <div className="grid">
        <div className="stack">
          {page === "Design Studio" && p.architecture && (
            <p>{p.architecture.recommended_topology}</p>
          )}
          {page === "Design Studio" && <Architecture />}
          {!test && (
            <section className="card">
              <h2>Design brief</h2>
              <p className="eqBrief">{p.brief}</p>
            </section>
          )}
          {page !== "Design Studio" && (
            <section className="card">
              <div className="row">
                <h2>ADE Maestro test plan</h2>
                <small>Not run</small>
              </div>
              {plan.map(([k, v]) => (
                <div key={k}>
                  <h3 style={{ margin: "18px 0 4px" }}>{k}</h3>
                  <p className="muted">{v}</p>
                </div>
              ))}
            </section>
          )}
        </div>
        <aside className="card eqSide">
          <h2>Requirements</h2>
          {eqFields(p.eq).map(([k, v]) => (
            <div className="row" key={k}>
              <small>{k}</small>
              <b>{v || "Unspecified"}</b>
            </div>
          ))}
          <div className="line" />
          <p className="muted">
            No PDK or Cadence session is connected. Device sizing and
            verification are pending.
          </p>
          {!test && (
            <Button
              className="wide primary"
              icon="Simulation"
              onClick={() => go("Simulation")}
            >
              View test plan
            </Button>
          )}
          <Button
            className="wide"
            icon="download"
            onClick={() =>
              download("CTLE-design-brief.json", {
                ...p,
                testPlan: plan,
                status:
                  "Proposal only. No PDK checks, Cadence cells or simulation results.",
              })
            }
          >
            Export brief and test plan
          </Button>
        </aside>
      </div>
    </>
  );
}
