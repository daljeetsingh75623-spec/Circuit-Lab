import { useEffect, useRef, useState } from "react";
import { Button, Header, Icon, Modal } from "./ui";
import {
  listProjects,
  createProject,
  listProjectDesigns,
  createDesign,
  request,
  API_BASE_URL,
} from "./api";
import { Boundary, Tracker, Card, Details } from "./WorkflowCards";
import { version } from "../package.json";
import { compose, ctleExample, seed } from "./design";
import { localRequirements } from "./chatDesign";
import { Matches } from "./DesignReview";
import { localMatches } from "./circuitMatches";
import "./assistant.css";

const params = new URLSearchParams(location.search);
const examples = { opamp: compose(seed()), ctle: ctleExample };
const pages = {
  Home: "./",
  Projects: "./#projects",
  "Design Studio": "./#studio",
  Simulation: "./#simulation",
  Reports: "./#reports",
};
const hints = {
  supply_voltage: "supply voltage (e.g. VDD 1.8 V)",
  load_capacitance: "output load (e.g. load 2 pF)",
  power_budget: "power budget (e.g. power 1 mW)",
  pvt_corners: "PVT corners (e.g. TT, SS and FF corners)",
};
function Requirements({ req }) {
  const missing = (req.missing_parameters || []).map(
    (k) => hints[k] || k.replaceAll("_", " "),
  );
  if (!req.circuit_type) missing.unshift("circuit type");
  const issues = [
    ...(req.conflicting_requirements || []),
    ...(req.ambiguous_values || []),
  ];
  return (
    <section className="eaReview">
      <strong>Design brief</strong>
      <p>
        {[
          req.circuit_type,
          req.pdk_name || req.process_node,
          req.supply_voltage,
          ...(req.electrical_specifications || []).map((s) =>
            [s.name, s.value, s.unit].filter((v) => v != null).join(" "),
          ),
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
      {missing.length > 0 && <p>Please specify the {missing.join(", ")}.</p>}
      {req.circuit_type &&
        !/op[- \u2010-\u2015]?amp|operational amplifier|ctle|continuous[- ]time linear equalizer/i.test(
          req.circuit_type,
        ) && (
          <p>
            Studio will show the approved architecture. The interactive
            schematic demo supports op-amps and CTLEs.
          </p>
        )}
      {issues.map((issue, i) => (
        <p key={i}>{issue}</p>
      ))}
    </section>
  );
}

const cache = "circuitLabThreads:" + API_BASE_URL;
const last = "circuitLast:" + API_BASE_URL;
function newId() {
  return (
    crypto.randomUUID?.() ||
    Array.from(crypto.getRandomValues(new Uint8Array(16)), (n) =>
      n.toString(16).padStart(2, "0"),
    ).join("")
  );
}
function read(key) {
  try {
    return JSON.parse(localStorage[key] || "[]");
  } catch {
    return [];
  }
}
function historyList() {
  const saved = read(cache);
  return [
    ...saved,
    ...read("circuitLabChats")
      .filter((t) => !saved.some((s) => s.id === t.id))
      .map((t) => ({ ...t, legacy: true })),
  ];
}
function studio(run) {
  location.assign("./?approved=" + run.id + "#studio");
}
const labels = {
  generic: "Continue with Generic Simulation",
  setup: "Configure PDK Path",
  edit: "Modify Design",
  retry: "Retry Validation",
  resume: "Resume",
  cancel: "Cancel",
  approve: "Approve & Open Design Studio",
  studio: "Open Design Studio",
};
export default function Assistant() {
  const [chats, setChats] = useState(historyList);
  const [id, setId] = useState(
    params.has("new") || params.has("example")
      ? ""
      : params.get("conversation") ||
          sessionStorage.circuitLabDesignId ||
          localStorage[last] ||
          "",
  );
  const active = chats.find((c) => c.id === id);
  const [diagnostics, setDiagnostics] = useState(null);
  const [jump, setJump] = useState(false);
  const follow = useRef(true),
    locked = useRef(false),
    submission = useRef(null);
  const [projects, setProjects] = useState([]);
  const [offline, setOffline] = useState(null);
  const [dialog, setDialog] = useState(params.has("new") ? "New project" : "");
  const [name, setName] = useState("");
  const [input, setInput] = useState(examples[params.get("example")] || "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sidebar, setSidebar] = useState(
    () => !matchMedia("(max-width: 760px)").matches,
  );
  const [pending, setPending] = useState("");

  const scroll = useRef(null),
    field = useRef(null);
  const workflow = active?.run;
  const live = ["QUEUED", "IN_PROGRESS"].includes(workflow?.status);
  function merge(t) {
    setChats((list) => {
      const prev = list.find((c) => c.id === t.id);
      if ((prev?.cursor || 0) > (t.cursor || 0)) return list;
      const legacy = prev?.legacy ? prev : prev?.archive;
      const thread = { ...t, archive: legacy };
      const next = [thread, ...list.filter((x) => x.id !== t.id)];
      try {
        localStorage[cache] = JSON.stringify(
          next.filter((c) => !c.stub && !c.legacy).slice(0, 20),
        );
      } catch {}
      return next;
    });
  }
  useEffect(() => {
    history.replaceState(null, "", location.pathname);
    if (!id) {
      sessionStorage.removeItem("circuitLabDesignId");
      localStorage.removeItem(last);
    } else {
      sessionStorage.circuitLabDesignId = id;
      localStorage[last] = id;
    }
    let stop = false;
    async function connect() {
      try {
        const [diag, list, threads] = await Promise.all([
          request("/diagnostics"),
          listProjects(),
          request("/conversations"),
        ]);
        if (stop) return;
        setOffline(false);
        setDiagnostics(diag);
        setProjects(list);
        setChats((prev) => [
          ...prev,
          ...threads
            .filter((t) => !prev.some((x) => x.id === t.id))
            .map((t) => ({ ...t, stub: true, messages: [] })),
        ]);
      } catch {
        if (!stop) setOffline(true);
      }
    }
    connect();
    const timer = setInterval(connect, 6000);
    return () => {
      stop = true;
      clearInterval(timer);
    };
  }, [id]);
  useEffect(() => {
    if (!id || active?.local || offline !== false) return;
    let stop = false,
      stream,
      fetching = false,
      again = false;
    async function sync() {
      if (fetching) {
        again = true;
        return;
      }
      fetching = true;
      try {
        const t = await request("/conversations/" + id + "/messages");
        if (!stop) merge(t);
      } catch (e) {
        if (!stop) {
          if (e instanceof TypeError || e.name === "TimeoutError")
            setOffline(true);
          else setError(e.message);
        }
      } finally {
        fetching = false;
        if (again && !stop) {
          again = false;
          sync();
        }
      }
    }
    sync();
    if (live && window.EventSource) {
      stream = new EventSource(
        API_BASE_URL +
          "/workflows/" +
          workflow.id +
          "/events?after=" +
          active.cursor,
      );
      stream.onmessage = sync;
      stream.onerror = () => {
        stream.close();
        sync();
      };
    }
    const timer = setInterval(sync, live ? 1500 : 4500);
    return () => {
      stop = true;
      stream?.close();
      clearInterval(timer);
    };
  }, [id, offline, workflow?.id, live, active?.local]);
  function latest() {
    const el = scroll.current;
    follow.current = true;
    setJump(false);
    el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }
  useEffect(() => {
    if (follow.current) latest();
  }, [active?.cursor, id, pending, active?.messages?.length]);
  function select(t) {
    follow.current = true;
    setJump(false);
    setId(t?.id || "");
    setDialog("");
    setInput("");
    setName("");
    setError("");
    if (matchMedia("(max-width: 760px)").matches) setSidebar(false);
    field.current?.focus();
  }
  async function run(fn) {
    if (locked.current) return;
    locked.current = true;
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      if (e instanceof TypeError || e.name === "TimeoutError") setOffline(true);
      setError(e.message + " · Retry when connected.");
    } finally {
      locked.current = false;
      setBusy(false);
      setPending("");
    }
  }
  async function start(title, project) {
    const p = project || (await createProject(title));
    const designs = project ? await listProjectDesigns(p.id) : [];
    const d = designs[0] || (await createDesign(p.id, title));
    if (designs.length) return request("/conversations/" + d.id + "/messages");
    return { id: d.id, name: title, projectId: p.id, messages: [] };
  }
  function choose(title, project) {
    run(async () => {
      const t = await start(title, project);
      merge(t);
      select(t);
    });
  }
  function demo() {
    const t = {
      id: newId(),
      name: "Local Demo",
      local: true,
      messages: [],
    };
    merge(t);
    select(t);
  }
  function send() {
    const text = input.trim();
    if (!text || busy || (offline === true && !active?.local)) return;
    run(async () => {
      setPending(text);
      const t = active || (await start(text.slice(0, 56)));
      if (!active) {
        merge(t);
        setId(t.id);
      }
      if (t.local) {
        const req = localRequirements(text, t.req);
        const draft = { ...t, req };
        merge({
          ...draft,
          messages: [
            ...t.messages,
            { role: "user", text },
            {
              role: "assistant",
              text: "Local Demo · Unverified draft",
              req,
              ip: localMatches(draft),
            },
          ],
        });
      } else {
        if (
          submission.current?.id !== t.id ||
          submission.current?.text !== text
        )
          submission.current = {
            id: t.id,
            text,
            request_id: newId(),
          };
        const result = await request("/conversations/" + t.id + "/messages", {
          method: "POST",
          body: JSON.stringify(submission.current),
        });
        submission.current = null;
        merge(result);
        if (result.run?.approved_at && /^approve/i.test(text))
          studio(result.run);
      }
      setInput("");
    });
  }
  function act(action) {
    if (action === "edit") {
      field.current.focus();
      return;
    }
    if (action === "setup") {
      setDialog("PDK setup");
      return;
    }
    if (action === "studio") return studio(workflow);
    run(async () => {
      const t = await request("/workflows/" + workflow.id + "/" + action, {
        method: "POST",
      });
      merge(t);
      if (action === "approve" && t.run?.approved_at) studio(t.run);
    });
  }
  const empty =
    !active?.messages?.length && !pending && !active?.archive && !active?.stub;
  const existing = chats.filter(
    (c) => c.local || !projects.some((p) => p.id === c.projectId),
  );
  const archive = active?.archive;
  return (
    <>
      <Header
        page="Chat"
        go={(page) =>
          page === "More"
            ? setDialog("More")
            : page === "Design Studio" && active
              ? workflow?.approved_at
                ? studio(workflow)
                : setError(
                    "Complete architecture approval to open this design.",
                  )
              : location.assign(pages[page])
        }
      />
      <div className="eaShell">
        {sidebar && (
          <>
            <button
              className="eaShade"
              aria-label="Dismiss sidebar"
              onClick={() => setSidebar(false)}
            />
            <aside className="eaSidebar" aria-label="Projects and chats">
              <div className="row">
                <Button
                  icon="edit"
                  disabled={busy}
                  onClick={() => select(null)}
                >
                  New chat
                </Button>
                <Button
                  icon="close"
                  label="Hide sidebar"
                  onClick={() => setSidebar(false)}
                />
              </div>
              <Button
                icon="plus"
                disabled={busy}
                onClick={() => setDialog("New project")}
              >
                New project
              </Button>
              <Button
                icon="Projects"
                disabled={busy}
                onClick={() => setDialog("Existing projects")}
              >
                Existing projects
              </Button>
              <Button onClick={demo} disabled={busy}>
                Start Local Demo
              </Button>
              <h2>Chat history</h2>
              <div className="eaHistory">
                {chats
                  .filter((c) => c.stub || c.messages.length)
                  .map((c) => (
                    <button
                      key={c.id}
                      title={c.name}
                      aria-current={id === c.id}
                      disabled={busy}
                      onClick={() => select(c)}
                    >
                      <span>{c.name}</span>
                    </button>
                  ))}
                {!chats.some((c) => c.stub || c.messages.length) && (
                  <small>No conversations yet</small>
                )}
              </div>
            </aside>
          </>
        )}
        <main className="eaMain">
          <div className="eaTitle">
            {!sidebar && (
              <Button
                icon="panel"
                label="Show sidebar"
                onClick={() => setSidebar(true)}
              />
            )}
            <span>{active?.name || "Circuit assistant"}</span>
            <button
              className="connection"
              onClick={() => setDialog("Diagnostics")}
            >
              {offline === null
                ? "Connecting…"
                : offline
                  ? "Backend Disconnected"
                  : "Backend Connected"}
            </button>
          </div>

          <div
            className="eaScroll"
            ref={scroll}
            onScroll={(e) => {
              const el = e.currentTarget;
              if (el.scrollHeight - el.scrollTop - el.clientHeight < 65) {
                follow.current = true;
                setJump(false);
              } else if (!follow.current) setJump(true);
            }}
            onWheel={(e) => {
              if (e.deltaY < 0) {
                follow.current = false;
                setJump(true);
              }
            }}
            onTouchStart={() => {
              follow.current = false;
            }}
            onKeyDown={(e) => {
              if (e.key === "PageUp") follow.current = false;
            }}
          >
            <div className="eaThread" role="log">
              {empty && (
                <div className="eaWelcome">
                  <Icon name="chip" size={36} />
                  <h1>What would you like to design?</h1>
                  <p>Describe your circuit and its performance targets.</p>
                </div>
              )}

              {active?.stub && <p>Loading history…</p>}
              {active?.saved_review && (
                <section className="eaReview">
                  <Details
                    title="Previous backend design"
                    value={active.saved_review}
                  />
                </section>
              )}
              {archive && (
                <>
                  <small>Previous browser history</small>
                  {archive.messages.map((m, i) => (
                    <div key={i} className={"eaMessage " + m.role}>
                      {m.text}
                    </div>
                  ))}
                  <section className="eaReview">
                    <Details
                      title="Saved browser review"
                      value={{
                        brief: archive.req,
                        research: archive.ip,
                        architecture: archive.arch,
                      }}
                    />
                  </section>
                </>
              )}
              {active?.messages.map((m, i) => (
                <Boundary key={m.message_id || i}>
                  <div className={"eaMessage " + m.role}>
                    {m.role === "assistant" && m.revision > 0 && (
                      <small>Rev {m.revision} · </small>
                    )}
                    {m.text}
                  </div>
                  {m.card && (
                    <section className="eaReview">
                      <Card message={m} />
                    </section>
                  )}
                  {m.req && <Requirements req={m.req} />}
                  {m.ip && <Matches ip={m.ip} req={m.req} local />}
                </Boundary>
              ))}
              {active?.legacy && active.req && (
                <section className="eaReview">
                  <Details title="Saved browser review" value={active} />
                </section>
              )}
              {pending && <small>Saving prompt…</small>}
              {workflow && (
                <>
                  <Tracker run={workflow} />
                  {workflow.actions.includes("approve") && (
                    <small>
                      Review the component values and simulation plan. Edit
                      requirements in the prompt below before approving.
                    </small>
                  )}
                  <div className="flex wrap">
                    {workflow.actions.map((a) => (
                      <button
                        className={a === "approve" ? "primary" : ""}
                        disabled={busy || (offline && a !== "setup")}
                        key={a}
                        onClick={() => act(a)}
                      >
                        {labels[a]}
                      </button>
                    ))}
                  </div>
                </>
              )}
            </div>
          </div>
          <div className="eaDock">
            {jump && <button onClick={latest}>Jump to latest ↓</button>}
            {offline && (
              <p role="status">
                Backend Disconnected · Workflow execution and PDK verification
                unavailable. Reconnecting…
              </p>
            )}
            {!dialog && error && <p role="alert">{error}</p>}
            <div className="eaComposer">
              <textarea
                id="message"
                ref={field}
                rows="1"
                aria-label="Engineering prompt"
                placeholder="Describe your circuit or ask a question"
                value={pending ? "" : input}
                readOnly={busy}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (
                    e.key === "Enter" &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing
                  ) {
                    e.preventDefault();
                    send();
                  }
                }}
              />
              <Button
                icon="send"
                label="Send"
                className="primary"
                onClick={send}
                disabled={
                  busy || (offline !== false && !active?.local) || !input.trim()
                }
              />
            </div>

            <small>
              {active?.local
                ? "Local Demo · Browser only · Unverified"
                : live
                  ? workflow.stages.find((x) => x.status === "IN_PROGRESS")
                      ?.operation || "Queued"
                  : workflow
                    ? "Revision " +
                      workflow.revision +
                      " · " +
                      workflow.status.replaceAll("_", " ")
                    : offline
                      ? "Cached history only"
                      : "Chat history saved on the backend"}
            </small>
          </div>
        </main>
      </div>
      {dialog && (
        <Modal
          title={dialog}
          close={() => {
            setDialog("");
            setError("");
          }}
        >
          {dialog === "Diagnostics" ? (
            <section className="eaReview">
              <p>{offline ? "Backend Disconnected" : "Backend Connected"}</p>
              <p>
                LLM{" "}
                {diagnostics?.llm_configured
                  ? "configured · reachability untested"
                  : "unavailable"}{" "}
                · PDK {diagnostics?.pdk_available ? "Available" : "unavailable"}{" "}
                · ngspice{" "}
                {diagnostics?.ngspice_available ? "Available" : "unavailable"}
              </p>
              <Details
                title="Configuration"
                open
                value={{ frontend: version, ...diagnostics }}
              />
            </section>
          ) : dialog === "PDK setup" ? (
            <section>
              <h3>View Setup Instructions</h3>
              <p>
                Install open_pdks SKY130A. Set SKY130A_PATH in backend/.env to
                the sky130A directory containing libs.tech/ngspice and
                libs.ref/sky130_fd_pr. Set NGSPICE_BIN to the ngspice
                executable. Restart the API, then choose Retry Validation.
              </p>
            </section>
          ) : dialog === "More" ? (
            <div className="stack">
              <Button icon="edit" disabled={busy} onClick={() => select(null)}>
                New chat
              </Button>
              <Button
                icon="plus"
                disabled={busy}
                onClick={() => setDialog("New project")}
              >
                New project
              </Button>
              <Button
                icon="Projects"
                disabled={busy}
                onClick={() => setDialog("Existing projects")}
              >
                Existing projects
              </Button>
            </div>
          ) : dialog === "New project" ? (
            <form
              className="stack"
              onSubmit={(e) => {
                e.preventDefault();
                choose(name.trim());
              }}
            >
              <input
                autoFocus
                required
                maxLength={255}
                aria-label="Project name"
                placeholder="Project name"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
              <button
                className="primary"
                disabled={busy || offline !== false || !name.trim()}
              >
                Create project
              </button>
            </form>
          ) : (
            <div className="stack">
              {!projects.length && !existing.length && <p>No projects yet.</p>}
              {projects.map((p) => (
                <button
                  disabled={busy}
                  key={p.id}
                  onClick={() => choose(p.name, p)}
                >
                  {p.name}
                </button>
              ))}
              {existing.map((c) => (
                <button disabled={busy} key={c.id} onClick={() => select(c)}>
                  {c.name}
                </button>
              ))}
            </div>
          )}
          {error && <p role="alert">{error}</p>}
        </Modal>
      )}
    </>
  );
}
