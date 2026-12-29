import { useEffect, useRef, useState } from "react";
import { Button, Header, Icon, Modal } from "./ui";
import {
  listProjects,
  createProject,
  listProjectDesigns,
  createDesign,
  reviewDesign,
  checkPdk,
  analyzeRequirements,
  generateArchitecture,
  approveArchitecture,
  approveRequirements,
  sendChatMessage,
} from "./api";
import { compose, ctleExample, seed } from "./design";
import { localRequirements, openStudio } from "./chatDesign";
import { Matches, DesignReview } from "./DesignReview";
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

function historyList() {
  return JSON.parse(localStorage.circuitLabChats || "[]");
}
export default function Assistant() {
  const [chats, setChats] = useState(historyList);
  const [id, setId] = useState(
    params.has("example") || params.has("new")
      ? ""
      : sessionStorage.circuitLabDesignId,
  );
  const active = chats.find((c) => c.id === id);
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
  const reviewVersion = useRef(0);
  const scroll = useRef(null);
  const field = useRef(null);
  useEffect(() => {
    listProjects()
      .then((list) => {
        setProjects(list);
        setOffline(false);
      })
      .catch((e) => {
        if (e instanceof TypeError) setOffline(true);
        else {
          setOffline(false);
          setError(e.message);
        }
      });
    if (location.search) {
      if (params.has("new") || params.has("example"))
        sessionStorage.removeItem("circuitLabDesignId");
      history.replaceState(null, "", location.pathname);
    }
  }, []);
  useEffect(() => {
    if (!active || offline !== false || active.local || busy) return;
    const version = reviewVersion.current;
    let cancelled = false;
    reviewDesign(id)
      .then((review) => {
        if (!cancelled && reviewVersion.current === version)
          setChats((list) =>
            list.map((thread) =>
              thread.id === id ? { ...thread, ...review } : thread,
            ),
          );
      })
      .catch(() => {
        if (!cancelled && reviewVersion.current === version)
          setError(
            "Could not refresh the saved design. Showing cached results.",
          );
      });
    return () => {
      cancelled = true;
    };
  }, [id, offline, active?.local]);
  useEffect(() => {
    scroll.current.scrollTop = scroll.current.scrollHeight;
  }, [active, pending, error]);
  function save(thread, replacedId) {
    const next = [
      thread,
      ...historyList().filter((t) => t.id !== thread.id && t.id !== replacedId),
    ];
    localStorage.circuitLabChats = JSON.stringify(next);
    setChats(next);
  }
  function select(thread) {
    setId(thread?.id);
    if (thread) sessionStorage.circuitLabDesignId = thread.id;
    else sessionStorage.removeItem("circuitLabDesignId");
    setDialog("");
    setName("");
    setInput("");
    setError("");
    if (matchMedia("(max-width: 760px)").matches) setSidebar(false);
    field.current.focus();
  }
  async function run(action) {
    if (busy) return;
    reviewVersion.current++;
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError(e.message || "Request failed. Please try again.");
    } finally {
      setBusy(false);
      setPending("");
    }
  }
  async function start(title, project, forceBackend = false) {
    if (!project && offline && !forceBackend)
      return {
        id: crypto.randomUUID(),
        name: title,
        local: true,
        messages: [],
      };
    const p = project || (await createProject(title));
    if (!project) setProjects((prev) => [p, ...prev]);
    const designs = project ? await listProjectDesigns(p.id) : [];
    const design = designs[0] || (await createDesign(p.id, title));
    const cached = chats.find((c) => c.id === design.id);
    const review = designs.length ? await reviewDesign(design.id) : {};
    const req = review.req;
    return {
      id: design.id,
      projectId: p.id,
      name: title,
      ...review,
      messages:
        cached?.messages ||
        (req?.raw_prompt ? [{ role: "user", text: req.raw_prompt }] : []),
    };
  }
  function choose(title, project) {
    run(async () => {
      const thread = await start(title, project);
      save(thread);
      select(thread);
    });
  }
  function send() {
    const text = input.trim();
    if (!text || busy || offline === null) return;
    run(async () => {
      setPending(text);
      const thread = active || (await start(text.slice(0, 56)));
      if (!active) {
        save(thread);
        setId(thread.id);
        sessionStorage.circuitLabDesignId = thread.id;
      }
      const response = thread.local
        ? {
            reply: "I’ve updated your local design brief.",
            extracted_requirements: localRequirements(text, thread.req),
          }
        : await sendChatMessage(text, thread.id);
      const next = {
        ...thread,
        ...(response.extracted_requirements
          ? {
              req: response.extracted_requirements,
              arch: null,
              ready: false,
              compatible: false,
              complete: null,
            }
          : {}),
        ip: response.ip_decision || thread.ip,
        messages: [
          ...thread.messages,
          { role: "user", text },
          { role: "assistant", text: response.reply },
        ],
      };
      save(next);
      setInput("");
      if (response.extracted_requirements && !thread.local) {
        const review = await reviewDesign(thread.id);
        save({ ...next, ...review });
      }
    });
  }
  function check(metadata) {
    run(async () => {
      if (metadata.io_vdd_v < metadata.nominal_vdd_v)
        throw new Error("Check the I/O limit and nominal supply.");
      if (parseFloat(active.req.supply_voltage) > metadata.nominal_vdd_v)
        throw new Error(
          "Supply exceeds nominal VDD. Check the supply or choose a suitable PDK.",
        );
      await checkPdk(id, metadata);
      save({ ...active, ...(await reviewDesign(id)) });
    });
  }
  function advance() {
    run(async () => {
      if (active.local) {
        const thread = await start(active.name, null, true);
        await analyzeRequirements(thread.id, active.req.raw_prompt);
        const next = {
          ...thread,
          messages: active.messages,
          ...(await reviewDesign(thread.id)),
        };
        save(next, id);
        select(next);
        setOffline(false);
        return;
      }
      const review = await reviewDesign(id);
      save({ ...active, ...review });
      if (
        !review.complete ||
        !review.compatible ||
        !review.ip ||
        !active.ip ||
        active.complete == null
      )
        return;
      if (
        JSON.stringify(review.ip) !== JSON.stringify(active.ip) ||
        JSON.stringify(review.req) !== JSON.stringify(active.req) ||
        JSON.stringify(review.arch) !== JSON.stringify(active.arch)
      ) {
        throw new Error(
          "The design changed. Review the updated brief before continuing.",
        );
      }
      if (!review.arch) {
        if (!review.req.approved) await approveRequirements(id);
        save({ ...active, ...(await reviewDesign(id)) });
        await generateArchitecture(id);
      } else if (!review.arch.approved) {
        await approveArchitecture(id);
      }
      const next = { ...active, ...(await reviewDesign(id)) };
      save(next);
      if (
        next.ready &&
        next.arch?.approved &&
        next.req.approved &&
        next.ip &&
        next.compatible &&
        next.complete
      )
        openStudio(next, next.req);
    });
  }
  const matches =
    active?.local && active.req ? localMatches(active) : active?.ip;
  const empty = !active?.messages.length && !pending && !active?.req;
  const existing = chats.filter(
    (c) => c.local || !projects.some((p) => p.id === c.projectId),
  );
  return (
    <>
      <Header
        page="Chat"
        go={(page) =>
          page === "More"
            ? setDialog("More")
            : page === "Design Studio" && active
              ? active.ready
                ? advance()
                : setError(
                    "Finish the design brief, knowledge base review, PDK check and architecture approval before opening this design.",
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
              <h2>Chat history</h2>
              <div className="eaHistory">
                {chats
                  .filter((c) => c.messages.length)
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
                {!chats.some((c) => c.messages.length) && (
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
          </div>
          <div className="eaScroll" ref={scroll}>
            <div className="eaThread" role="log">
              {empty && (
                <div className="eaWelcome">
                  <Icon name="chip" size={36} />
                  <h1>What would you like to design?</h1>
                  <p>Describe your circuit and its performance targets.</p>
                </div>
              )}
              {active?.messages.map((m, i) => (
                <div key={i} className={"eaMessage " + m.role}>
                  {m.text}
                </div>
              ))}
              {pending && (
                <>
                  <div className="eaMessage user">{pending}</div>
                  <small>Thinking…</small>
                </>
              )}
              {active?.req && !pending && <Requirements req={active.req} />}
              {matches && !pending && (
                <Matches ip={matches} req={active.req} local={active.local} />
              )}
              {active?.req && !pending && (
                <>
                  <DesignReview
                    key={active.id + active.req.raw_prompt}
                    thread={active}
                    busy={busy}
                    check={check}
                    advance={advance}
                  />
                </>
              )}
            </div>
          </div>
          <div className="eaDock">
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
                disabled={busy || offline === null || !input.trim()}
              />
            </div>
            <small>
              {active?.local || (!active && offline) ? "Local demo · " : ""}
              Chats are saved in this browser.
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
          {dialog === "More" ? (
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
                disabled={busy || offline === null || !name.trim()}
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
