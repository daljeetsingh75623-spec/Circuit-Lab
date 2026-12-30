import { createRoot } from "react-dom/client";
import { useState, useLayoutEffect, useEffect } from "react";
import { ApprovedStudio, Boundary } from "./WorkflowCards";
import { request } from "./api";
import "./base.css";
import "./home.css";
import { Header, Icon, Modal } from "./ui";
import Chip from "./Chip";
import { Review } from "./Conversation";
import Assistant from "./Assistant";
import Equalizer from "./Equalizer";
import Studio from "./Studio";
import { seed, projects } from "./design";
function Home({ go, add }) {
  const [guide, show] = useState(false);
  const examples = [
    [
      "chip",
      "Two-stage op-amp",
      "Set gain, bandwidth and power targets for a 1.8 V amplifier in 180 nm CMOS.",
      0,
    ],
    [
      "flow",
      "Differential CTLE",
      "Review a gpdk045 equalizer with switchable peaking and common-mode feedback.",
      3,
    ],
    [
      "Design Studio",
      "Gain optimisation",
      "Investigate a missed gain target and compare two design revisions.",
      1,
    ],
  ];

  function example(j) {
    if (j === 1) add({ ...seed(), name: "Gain check · Example" });
    else location.assign("chat.html?example=" + (j === 3 ? "ctle" : "opamp"));
  }
  return (
    <>
      <section className="hero">
        <div>
          <div className="eyebrow">ANALOG IC DESIGN</div>
          <h1>
            Circuit design
            <br />
            workspace
          </h1>
          <p>
            Define circuit requirements, inspect the schematic and compare
            simulation results across revisions.
          </p>

          <div className="chatStart flex wrap">
            <button
              className="primary"
              onClick={() => location.assign("chat.html")}
            >
              <Icon name="chat" size={18} />
              {sessionStorage.circuitLabDesignId
                ? "Continue chat"
                : "Start chat"}
            </button>
            <button onClick={() => go("Design Studio")}>
              Resume design <Icon name="arrow" size={16} />
            </button>
          </div>
        </div>
        <Chip />
      </section>
      <div className="row">
        <h2>Design examples</h2>
        <button className="link" onClick={() => show(true)}>
          Workflow guide <Icon name="arrow" size={16} />
        </button>
      </div>
      <div className="examples">
        {examples.map(([k, title, desc, j]) => (
          <button key={k} className="tile" onClick={() => example(j)}>
            <div className="row">
              <Icon name={k} size={23} />
              <Icon name="arrow" size={17} />
            </div>
            <h3>{title}</h3>
            <p>{desc}</p>
          </button>
        ))}
      </div>
      <footer className="row">
        <span>Projects saved in this browser</span>
        <span>Scripted assistant · Illustrative simulation data</span>
      </footer>
      {guide && (
        <Modal title="How the agents work together" close={() => show(false)}>
          <h3>1 · Define the circuit</h3>
          <p>
            The Copilot collects your brief. Confirm the targets and review the
            architecture proposal.
          </p>
          <h3>2 · Inspect the schematic</h3>
          <p>
            The design agent prepares the schematic and netlist. Select a
            transistor to change its width.
          </p>
          <h3>3 · Review and optimise</h3>
          <p>
            Compare sample results with your targets. Approve a change to create
            a revision, then compare the two runs.
          </p>
          <button className="primary" onClick={() => go("Design Studio")}>
            Open Design Studio
          </button>
        </Modal>
      )}
    </>
  );
}
function Projects({ list, open }) {
  const [threads, setThreads] = useState([]);
  useEffect(() => {
    request("/conversations")
      .then(setThreads)
      .catch(() => setThreads(null));
  }, []);
  return (
    <>
      <div className="row intro">
        <div>
          <h1>Projects</h1>
          <div className="muted">Analog IC design workspace</div>
        </div>
        <button
          className="primary"
          onClick={() => location.assign("chat.html?new")}
        >
          + New project
        </button>
      </div>
      <div className="stack">
        {threads === null && (
          <p>Backend Disconnected · Showing local projects</p>
        )}
        {threads?.map((t) => (
          <div className="row card" key={t.id}>
            <h2>{t.name}</h2>
            <button
              onClick={() => location.assign("chat.html?conversation=" + t.id)}
            >
              Open conversation
            </button>
          </div>
        ))}
        {list.map((x, j) => (
          <div className="row card" key={j}>
            <div>
              <h2>{x.name}</h2>
              <small>
                Rev {x.rev} ·{" "}
                {x.eq
                  ? "CTLE architecture"
                  : x.approved
                    ? "Two-stage op-amp"
                    : "Awaiting approval"}
              </small>
            </div>
            <button onClick={() => open(j)}>Open studio →</button>
          </div>
        ))}
      </div>
    </>
  );
}
const destinations = {
  "#studio": "Design Studio",
  "#projects": "Projects",
  "#simulation": "Simulation",
  "#reports": "Reports",
};
function App() {
  const [list, setList] = useState(projects);
  const [index, select] = useState(() =>
    list[+localStorage.viraCurrent] ? +localStorage.viraCurrent : 0,
  );
  const [page, setPage] = useState(destinations[location.hash] || "Home");
  const [modal, show] = useState(null);
  const p = list[index],
    eq = p.eq && page !== "Projects",
    home = page === "Home";
  useLayoutEffect(() => {
    document.body.classList.toggle("landing", home);
    document.title = "Circuit Lab • " + page;
    if (destinations[location.hash])
      history.replaceState(null, "", location.pathname);
  }, [page, home]);
  function go(k) {
    if (k === "More") return show(k);
    show(null);
    setPage(k);
    scrollTo(0, 0);
  }
  function save(next) {
    setList(next);
    localStorage.viraDemo = JSON.stringify(next);
  }
  function open(j, k = "Design Studio") {
    localStorage.viraCurrent = j;
    select(j);
    go(k);
  }
  return (
    <>
      <Header {...{ page, eq, go }} />
      <main id="app">
        {home ? (
          <Home
            go={go}
            add={(x) => {
              save([x, ...list]);
              open(0, "Simulation");
            }}
          />
        ) : page === "Projects" ? (
          <Projects {...{ list, open }} />
        ) : eq ? (
          <Equalizer {...{ page, p, go }} />
        ) : (
          <Studio
            {...{ p, page, go, modal, show }}
            update={(x) => save(list.map((v, j) => (j === index ? x : v)))}
          />
        )}
        {!home && !eq && (
          <footer className="row sub">
            <span>
              <span className="dot" />
              Demo workspace · Illustrative results only
            </span>
            <span>Circuit Lab / Pre-layout design</span>
          </footer>
        )}
      </main>
    </>
  );
}
const chat = location.pathname.endsWith("/chat.html"),
  review = location.pathname.endsWith("/requirements.html");
if (review && !sessionStorage.viraBrief) location.replace("./");
else {
  document.body.classList.toggle("chatPage", chat);
  const approved = new URLSearchParams(location.search).get("approved");
  createRoot(document.getElementById("root")).render(
    <Boundary>
      {chat ? (
        <Assistant />
      ) : review ? (
        <Review />
      ) : approved ? (
        <ApprovedStudio id={approved} />
      ) : (
        <App />
      )}
    </Boundary>,
  );
}
