import { Button, Modal } from "./ui";
import Board, { exportDesign } from "./Board";
import Copilot from "./Copilot";
import { keys, labels, units } from "./design";
function revise(p, changes) {
  const history = p.data
    ? [
        ...p.history,
        {
          revision: p.rev,
          values: p.data,
          sizes: p.sizes,
          spec: p.spec,
          cc: p.cc,
        },
      ]
    : p.history;
  return { ...p, history, rev: p.rev + 1, data: null, chat: [], ...changes };
}
function History({ p }) {
  return (
    <div className="card scroll">
      <h2>Revision history</h2>
      <table>
        <thead>
          <tr>
            <th>Rev</th>
            {labels.map((l) => (
              <th key={l}>{l}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {[...p.history, { revision: p.rev, values: p.data }].map((r) => (
            <tr key={r.revision}>
              <td>{r.revision}</td>
              {units.map((u, j) => (
                <td key={u}>{r.values ? r.values[j] + " " + u : "—"}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function Plot({ p }) {
  let pts = Array.from({ length: 181 }, (_, j) => {
    let g =
      p.data[0] -
      10 *
        Math.log10(
          1 +
            (10 ** (j / 20) / ((p.data[1] * 1e6) / 10 ** (p.data[0] / 20))) **
              2,
        );
    return 50 + j * 3.5 + "," + (165 - 1.8 * g);
  }).join(" ");

  return (
    <>
      <svg
        className="plot"
        viewBox="0 0 720 280"
        fill="currentColor"
        fontSize="14"
      >
        {[80, 60, 40, 20, 0, -20, -40].map((g, j) => (
          <g key={g}>
            <path stroke="#8496af66" d={"M50 " + (21 + j * 36) + "h630"} />
            <text x="10" y={26 + j * 36}>
              {g}
            </text>
          </g>
        ))}
        <polyline
          points={pts}
          stroke="var(--wire)"
          strokeWidth="3"
          fill="none"
        />
        {["1 Hz", "1 kHz", "1 MHz", "1 GHz"].map((t, j) => (
          <text key={t} x={39 + 207 * j} y="266">
            {t}
          </text>
        ))}
      </svg>
      <small>
        Illustrative single-pole curve · DEMO-R{p.rev} · 27 °C · No PDK
        connected
      </small>
    </>
  );
}
const arch = "Architecture review",
  run = "Pre-layout simulation",
  targets = "Design targets";
const future = ["Knowledge & IP", "Layout", "Verification"];
const notes = [
  "The example compares two topologies. Research retrieval and PDK compatibility checks are pending.",
  "Planned after pre-layout approval. Placement, routing and extraction require a compatible process design kit.",
  "DRC, LVS, ERC and post-layout simulation are pending. Pre-layout results alone cannot establish manufacturing readiness.",
];
function Dialog({ p, modal, show, update, go }) {
  const device = typeof modal === "number";
  const close = () => show(null);
  function finish(next) {
    update(next);
    close();
  }
  function simulate(next) {
    finish({
      ...next,
      data: next.cc === 1.8 ? [64, 11.2, 65, 0.91] : [55, 8, 52, 0.8],
    });
    go("Simulation");
  }
  function submit(e) {
    e.preventDefault();
    const f = new FormData(e.target);
    if (device) {
      const width = +f.get("width");
      return finish(
        width === p.sizes[modal]
          ? p
          : revise(p, {
              sizes: p.sizes.map((w, j) => (j === modal ? width : w)),
            }),
      );
    }
    const spec = keys.map((_, j) => +f.get("s" + j));
    finish({
      ...(String(spec) === String(p.spec) ? p : revise(p, { spec })),
      name: f.get("project").trim(),
    });
  }
  const title = device
    ? "M" + (modal + 1) + " · " + ([2, 3, 5].includes(modal) ? "PMOS" : "NMOS")
    : modal === "More"
      ? "Project workspace"
      : modal;
  return (
    <Modal {...{ title, close }}>
      {device && (
        <form className="stack" onSubmit={submit}>
          <label>
            Channel width (µm)
            <input
              id="w"
              name="width"
              type="number"
              required
              min="0.01"
              step="any"
              defaultValue={p.sizes[modal]}
            />
          </label>
          <small>
            Length {p.length || 0.5} µm · Saving updates the netlist and
            invalidates the previous run.
          </small>
          <button className="primary">Save new revision</button>
        </form>
      )}
      {modal === targets && (
        <form className="stack" onSubmit={submit}>
          <label>
            Project name
            <input
              name="project"
              required
              pattern=".*\S.*"
              maxLength={50}
              defaultValue={p.name}
            />
          </label>
          <div className="fields">
            {keys.map((k, j) => (
              <label key={k}>
                {k}
                <input
                  required
                  type="number"
                  step="any"
                  min="0.001"
                  name={"s" + j}
                  defaultValue={p.spec[j]}
                />
              </label>
            ))}
          </div>
          <small>180 nm CMOS · −40 °C to 125 °C · Two-stage demo</small>
          <button className="primary">Apply targets</button>
        </form>
      )}
      {modal === arch && p.architecture && (
        <>
          <h3>{p.architecture.recommended_topology}</h3>
          <p>{p.architecture.topology_rationale}</p>
          <small>
            {p.requirements.pdk_name} · Voltage check passed ·{" "}
            {p.ip.matches.length} matching circuits
          </small>
          {p.architecture.blocks.map((b) => (
            <p key={b.id}>
              <strong>{b.name}</strong> · {b.role}
            </p>
          ))}
        </>
      )}
      {modal === arch && !p.architecture && (
        <>
          <small>{p.brief || p.name} · 180 nm CMOS</small>
          <h3>Two-stage with Miller compensation</h3>
          <p>
            Separate gain and output stages allow tuning through the input pair
            and compensation capacitor. This is the supported demo architecture.
          </p>
          <h3>Alternative · Folded cascode</h3>
          <p>
            Consider for a single gain stage. Check voltage headroom before
            choosing this topology.
          </p>
          <small>
            PDK compatibility and reusable IP have not been checked.
          </small>
          {p.approved ? (
            "Approved for this demo"
          ) : (
            <button
              className="primary"
              onClick={() => finish({ ...p, approved: true })}
            >
              Approve two-stage design
            </button>
          )}
        </>
      )}
      {modal === "Review proposed changes" && (
        <>
          <small>
            Revision {p.rev} → {p.rev + 1} · Example candidate
          </small>
          <p>
            Input pair M1 / M2 width
            <br />
            {p.sizes[0]} / {p.sizes[1]} µm → 28 / 28 µm
          </p>
          <p>
            Miller capacitor Cc
            <br />
            {p.cc} pF → 1.8 pF
          </p>
          <p>
            Approval saves a new revision and loads illustrative results. No
            simulator is connected.
          </p>
          <button
            className="primary"
            onClick={() =>
              simulate(
                revise(p, { sizes: [28, 28, ...p.sizes.slice(2)], cc: 1.8 }),
              )
            }
          >
            Approve &amp; run demo
          </button>
        </>
      )}
      {modal === run && (
        <>
          <h3>AC sweep · Typical corner</h3>
          <p>
            1 Hz to 1 GHz · 27 °C
            <br />
            {p.spec[0]} V supply · {p.spec[1]} pF load
          </p>
          <small>
            This UI loads fixed sample data for the example op-amp. Edited
            values do not drive a SPICE calculation.
          </small>
          <Button icon="play" className="primary" onClick={() => simulate(p)}>
            Run demo simulation
          </Button>
        </>
      )}
      {modal === "Design revisions" && <History p={p} />}
      {modal === "More" &&
        [arch, ...future].map((k) => (
          <button key={k} onClick={() => show(k)}>
            {k}
          </button>
        ))}
      {future.includes(modal) && (
        <>
          {notes[future.indexOf(modal)]}
          <button onClick={() => show("More")}>Back</button>
        </>
      )}
    </Modal>
  );
}
export default function Studio(props) {
  const { p, page, show, modal } = props;
  if (
    p.architecture &&
    !/op[- \u2010-\u2015]?amp|operational amplifier/i.test(
      p.requirements.circuit_type,
    )
  ) {
    return (
      <section className="stack">
        <h1>{p.name}</h1>
        <h2>{p.architecture.recommended_topology}</h2>
        <p>{p.architecture.topology_rationale}</p>
        <small>
          {p.requirements.pdk_name} · {p.requirements.supply_voltage} ·
          Architecture preview only
        </small>
        {p.architecture.blocks.map((b) => (
          <div className="card" key={b.id}>
            <h3>{b.name}</h3>
            <p>{b.role}</p>
          </div>
        ))}
        {modal !== null && <Dialog {...props} />}
      </section>
    );
  }
  const pass = (j) =>
      p.data && (j === 3 ? p.data[j] <= p.spec[5] : p.data[j] >= p.spec[j + 2]),
    fails = () => labels.filter((_, j) => !pass(j)),
    target = (j) => (j === 3 ? "≤ " : "≥ ") + p.spec[j + 2] + " " + units[j];

  return (
    <>
      <div className="row intro">
        <div>
          <div className="flex">
            <h1>{p.name}</h1>
            <button className="rev" onClick={() => show("Design revisions")}>
              Rev {p.rev} ⌄
            </button>
          </div>
          <div className="muted">
            {p.architecture?.recommended_topology || "Two-stage op-amp"} ·{" "}
            {p.requirements?.pdk_name || "180 nm CMOS"} · {p.spec[0]} V ·{" "}
            {p.spec[1]} pF
          </div>
        </div>
        <div className="flex">
          <Button icon="schem" onClick={() => show(arch)}>
            Architecture
          </Button>
          <Button
            icon="play"
            className="primary"
            onClick={() => show(p.approved ? run : arch)}
          >
            Run simulation
          </Button>
        </div>
      </div>
      <div className="grid">
        <div className="stack">
          {page === "Design Studio" && <Board {...{ p, show }} />}
          <div className="card">
            <div className="row">
              <h2>Design targets</h2>
              <Button
                icon="sliders"
                className="link"
                onClick={() => show(targets)}
              >
                Edit targets
              </Button>
            </div>
            <div className="metrics">
              {labels.map((l, j) => (
                <div className="metric" key={l}>
                  <small>{l}</small>
                  <div className="num">
                    {p.data ? (
                      <>
                        {p.data[j]} <span>{units[j]}</span>
                      </>
                    ) : (
                      "—"
                    )}
                  </div>
                  <small className={!p.data ? "" : pass(j) ? "pass" : "fail"}>
                    {!p.data ? "Target " : pass(j) ? "✓ " : "✕ "}
                    {target(j)}
                  </small>
                </div>
              ))}
            </div>
          </div>
          {page === "Simulation" && (
            <div className="card detail">
              <h2>AC response · Gain (dB)</h2>
              {p.data ? (
                <Plot p={p} />
              ) : (
                <p>Run the demo to see a sample gain curve.</p>
              )}
            </div>
          )}
          {page !== "Design Studio" && <History p={p} />}
          {page === "Reports" && (
            <div className="card detail">
              <h2>Pre-layout package</h2>
              <small>Example data · Physical verification pending</small>
              {["json", "svg", "cir"].map((ext, j) => (
                <Button
                  key={ext}
                  icon="download"
                  onClick={() => exportDesign(p, ext)}
                >
                  {
                    [
                      "Design report (JSON)",
                      "Schematic (SVG)",
                      "Netlist (CIR)",
                    ][j]
                  }
                </Button>
              ))}
            </div>
          )}
        </div>
        <Copilot {...props} f={fails()} target={target} />
      </div>
      {modal !== null && <Dialog {...props} />}
    </>
  );
}
