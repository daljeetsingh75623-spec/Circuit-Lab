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
        const safeList = Array.isArray(list) ? list : [];
        setProjects(safeList);
        setProjectsList(safeList);
        const requestedProjectId = params.get("project");
        if (requestedProjectId) {
          const targetProj = safeList.find((p) => p.id === requestedProjectId);
          if (targetProj) {
            setActiveProject(targetProj);
            setExpandedProjects((prev) => ({ ...prev, [targetProj.id]: true }));
          }
        }
        setChats((prev) => {
          const validIds = new Set(threads.map((t) => t.id));
          const kept = prev.filter((c) => c.local || validIds.has(c.id));
          const next = [
            ...kept,
            ...threads
              .filter((t) => !kept.some((x) => x.id === t.id))
              .map((t) => ({ ...t, stub: true, messages: [] })),
          ];
          try {
            localStorage[cache] = JSON.stringify(
              next.filter((c) => !c.stub && !c.legacy).slice(0, 20),
            );
          } catch {}
          return next;
        });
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
    if (t) {
      const proj =
        projectsList.find((p) => p.id === t.projectId) ||
        projects.find((p) => p.id === t.projectId) ||
        null;
      setActiveProject(proj);
    }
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
    return request("/conversations", {
      method: "POST",
      body: JSON.stringify({
        name: title,
        project_id: project?.id ?? null,
      }),
    });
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
      name: "New chat",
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
      const t = active || (await start(text.slice(0, 56), activeProject));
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
    (c) => c.local || !c.projectId || !projects.some((p) => p.id === c.projectId),
  );
  const archive = active?.archive;
  const [menuId, setMenuId] = useState(null);
  const [renaming, setRenaming] = useState(null); // { id, name }
  const [moving, setMoving] = useState(null); // { id, name, projectId }
  const [projectsList, setProjectsList] = useState([]);
  const [expandedProjects, setExpandedProjects] = useState({});
  const [searchQuery, setSearchQuery] = useState("");
  const [activeProject, setActiveProject] = useState(null);
  const [projectMenu, setProjectMenu] = useState(null);
  const [editingProject, setEditingProject] = useState(null);
  const [creatingProject, setCreatingProject] = useState(false);
  const [newProjectName, setNewProjectName] = useState("");
  const [projectError, setProjectError] = useState("");
  const [deletingProject, setDeletingProject] = useState(null);
  const [confirmDelete, setConfirmDelete] = useState(null); // { id, name }

  const [searchResults, setSearchResults] = useState(null);

  useEffect(() => {
    request("/projects")
      .then((list) => setProjectsList(Array.isArray(list) ? list : []))
      .catch(() => setProjectsList([]));
  }, []);

  useEffect(() => {
    const q = searchQuery.trim();
    if (!q) {
      setSearchResults(null);
      return;
    }
    const timer = setTimeout(() => {
      request(`/conversations?q=${encodeURIComponent(q)}`)
        .then((rows) => setSearchResults(new Set(rows.map((r) => r.id))))
        .catch(() => setSearchResults(null));
    }, 180);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const matchesSearch = (c) => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return true;
    if (searchResults && searchResults.has(c.id)) return true;
    if (c.name.toLowerCase().includes(q)) return true;
    return (c.messages || []).some((m) =>
      String(m.text || m.content || "").toLowerCase().includes(q),
    );
  };

  useEffect(() => {
    if (!menuId) return;
    const close = () => setMenuId(null);
    window.addEventListener("click", close);
    return () => window.removeEventListener("click", close);
  }, [menuId]);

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
                  onClick={() => {
                    select(null);
                    setActiveProject(null);
                  }}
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
                onClick={() => {
                  setActiveProject(null);
                  setCreatingProject(true);
                }}
              >
                New project
              </Button>
              <input
                type="search"
                placeholder="Search chats..."
                aria-label="Search chats"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                style={{
                  marginTop: 4,
                  padding: "6px 10px",
                  fontSize: 13,
                  borderRadius: 6,
                }}
              />
              <h2 style={{ marginTop: 10 }}>Projects</h2>
              <div className="eaHistory">
                {projectsList.length === 0 ? (
                  <small>No projects yet</small>
                ) : (
                  projectsList.map((proj) => {
                    const isExpanded = !!expandedProjects[proj.id];
                    const projChats = chats.filter(
                      (c) =>
                        (c.stub || c.messages.length) &&
                        c.projectId === proj.id &&
                        matchesSearch(c),
                    );
                    return (
                      <div key={proj.id} style={{ display: "flex", flexDirection: "column" }}>
                        <div
                          style={{
                            position: "relative",
                            display: "flex",
                            alignItems: "center",
                            width: "100%",
                          }}
                        >
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedProjects((prev) => ({
                                ...prev,
                                [proj.id]: !prev[proj.id],
                              }))
                            }
                            style={{
                              width: 22,
                              padding: "4px 2px",
                              background: "transparent",
                              border: "none",
                              color: "var(--sub)",
                              flex: "none",
                            }}
                            aria-label={isExpanded ? "Collapse project" : "Expand project"}
                          >
                            {isExpanded ? "▾" : "▸"}
                          </button>
                          <button
                            type="button"
                            title={proj.name}
                            onClick={() => {
                              setActiveProject(proj);
                              select(null);
                            }}
                            style={{
                              flex: 1,
                              minWidth: 0,
                              justifyContent: "flex-start",
                              overflow: "hidden",
                              textOverflow: "ellipsis",
                              whiteSpace: "nowrap",
                              paddingRight: 28,
                              fontWeight: activeProject?.id === proj.id ? 600 : 400,
                            }}
                          >
                            <Icon name="Projects" size={14} />
                            <span style={{ overflow: "hidden", textOverflow: "ellipsis" }}>
                              {proj.name}
                            </span>
                          </button>
                          <button
                            type="button"
                            title="Project options"
                            aria-label={`Options for ${proj.name}`}
                            onClick={(e) => {
                              e.stopPropagation();
                              const rect = e.currentTarget.getBoundingClientRect();
                              setProjectMenu((prev) =>
                                prev?.id === proj.id
                                  ? null
                                  : { id: proj.id, top: rect.bottom + 4, left: rect.right + 6 },
                              );
                            }}
                            style={{
                              position: "absolute",
                              right: 4,
                              width: 24,
                              height: 24,
                              padding: 0,
                              background: "transparent",
                              border: "none",
                              color: "var(--sub)",
                              display: "grid",
                              placeItems: "center",
                            }}
                          >
                            ⋯
                          </button>
                          {projectMenu?.id === proj.id && (
                            <div
                              onClick={(e) => e.stopPropagation()}
                              style={{
                                position: "fixed",
                                left: projectMenu.left,
                                top: Math.min(projectMenu.top, window.innerHeight - 150),
                                zIndex: 1200,
                                background: "var(--panel)",
                                border: "1px solid var(--edge)",
                                borderRadius: 8,
                                padding: 4,
                                boxShadow: "0 12px 32px rgba(0,0,0,0.55)",
                                minWidth: 155,
                                display: "flex",
                                flexDirection: "column",
                                gap: 2,
                              }}
                            >
                              <button
                                type="button"
                                onClick={() => {
                                  setProjectMenu(null);
                                  setEditingProject({
                                    id: proj.id,
                                    name: proj.name,
                                    description: proj.description || "",
                                  });
                                }}
                                style={{
                                  width: "100%",
                                  justifyContent: "flex-start",
                                  gap: 8,
                                  padding: "6px 10px",
                                  background: "transparent",
                                  border: "none",
                                  fontSize: 13,
                                }}
                              >
                                <Icon name="edit" size={14} />
                                Rename / Settings
                              </button>
                              <div style={{ height: 1, background: "var(--edge)", margin: "2px 4px" }} />
                              <button
                                type="button"
                                onClick={() => {
                                  setProjectMenu(null);
                                  setDeletingProject(proj);
                                }}
                                style={{
                                  width: "100%",
                                  justifyContent: "flex-start",
                                  gap: 8,
                                  padding: "6px 10px",
                                  background: "transparent",
                                  border: "none",
                                  color: "var(--red)",
                                  fontSize: 13,
                                }}
                              >
                                Delete project
                              </button>
                            </div>
                          )}
                        </div>
                        {isExpanded && (
                          <div style={{ paddingLeft: 18, display: "flex", flexDirection: "column", gap: 2 }}>
                            {projChats.length === 0 ? (
                              <small style={{ padding: "4px 8px" }}>No chats in project</small>
                            ) : (
                              projChats.map((c) => (
                                <button
                                  key={c.id}
                                  title={c.name}
                                  aria-current={id === c.id}
                                  onClick={() => {
                                    setActiveProject(null);
                                    select(c);
                                  }}
                                  style={{
                                    justifyContent: "flex-start",
                                    fontSize: 13,
                                    overflow: "hidden",
                                    textOverflow: "ellipsis",
                                    whiteSpace: "nowrap",
                                  }}
                                >
                                  <span>{c.name}</span>
                                </button>
                              ))
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>

              <h2>Chats</h2>
              <div className="eaHistory">
                {chats
                  .filter((c) => {
                    if (!(c.stub || c.messages.length)) return false;
                    return matchesSearch(c);
                  })
                  .map((c) => (
                    <div
                      key={c.id}
                      style={{
                        position: "relative",
                        display: "flex",
                        alignItems: "center",
                        width: "100%",
                      }}
                    >
                      <button
                        title={c.name}
                        aria-current={id === c.id}
                        disabled={busy}
                        onClick={() => {
                          setMenuId(null);
                          select(c);
                        }}
                        style={{
                          flex: 1,
                          minWidth: 0,
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                          whiteSpace: "nowrap",
                          paddingRight: 28,
                        }}
                      >
                        <span style={{ overflow: "hidden", textOverflow: "ellipsis" }}>
                          {c.name}
                        </span>
                      </button>
                      <button
                        type="button"
                        title="More options"
                        aria-label={`Options for ${c.name}`}
                        disabled={busy}
                        onClick={(e) => {
                          e.stopPropagation();
                          const rect = e.currentTarget.getBoundingClientRect();
                          setMenuId((prev) =>
                            prev?.id === c.id
                              ? null
                              : { id: c.id, top: rect.bottom + 4, left: rect.right + 6 },
                          );
                        }}
                        style={{
                          position: "absolute",
                          right: 4,
                          width: 24,
                          height: 24,
                          padding: 0,
                          background: "transparent",
                          border: "none",
                          color: "var(--sub)",
                          display: "grid",
                          placeItems: "center",
                        }}
                      >
                        ⋯
                      </button>
                      {menuId?.id === c.id && (
                        <div
                          onClick={(e) => e.stopPropagation()}
                          style={{
                            position: "fixed",
                            left: menuId.left,
                            top: Math.min(menuId.top, window.innerHeight - 180),
                            zIndex: 1200,
                            background: "var(--panel)",
                            border: "1px solid var(--edge)",
                            borderRadius: 8,
                            padding: 4,
                            boxShadow: "0 12px 32px rgba(0,0,0,0.55)",
                            minWidth: 150,
                            display: "flex",
                            flexDirection: "column",
                            gap: 2,
                          }}
                        >
                          <button
                            type="button"
                            onClick={() => {
                              setMenuId(null);
                              setRenaming({ id: c.id, name: c.name });
                            }}
                            style={{
                              width: "100%",
                              justifyContent: "flex-start",
                              gap: 8,
                              padding: "6px 10px",
                              background: "transparent",
                              border: "none",
                              fontSize: 13,
                            }}
                          >
                            <Icon name="edit" size={14} />
                            Rename
                          </button>
                          <button
                            type="button"
                            onClick={async () => {
                              setMenuId(null);
                              setMoving({
                                id: c.id,
                                name: c.name,
                                projectId: c.projectId,
                              });
                              try {
                                const list = await request("/projects");
                                setProjectsList(Array.isArray(list) ? list : []);
                              } catch {
                                setProjectsList([]);
                              }
                            }}
                            style={{
                              width: "100%",
                              justifyContent: "flex-start",
                              gap: 8,
                              padding: "6px 10px",
                              background: "transparent",
                              border: "none",
                              fontSize: 13,
                            }}
                          >
                            <Icon name="Projects" size={14} />
                            Move to project
                          </button>
                          <div style={{ height: 1, background: "var(--edge)", margin: "2px 4px" }} />
                          <button
                            type="button"
                            onClick={() => {
                              setMenuId(null);
                              setConfirmDelete({ id: c.id, name: c.name });
                            }}
                            style={{
                              width: "100%",
                              justifyContent: "flex-start",
                              gap: 8,
                              padding: "6px 10px",
                              background: "transparent",
                              border: "none",
                              color: "var(--red)",
                              fontSize: 13,
                            }}
                          >
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                              <path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6" />
                            </svg>
                            Delete
                          </button>
                        </div>
                      )}
                    </div>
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
                  {activeProject && (
                    <div className="eaProjectBadge" style={{ fontSize: 13, fontWeight: 600, color: "var(--accent)", marginBottom: 4 }}>
                      New chat in {activeProject.name}
                    </div>
                  )}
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
                ? "Browser only · Unverified"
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
      {creatingProject && (
        <Modal
          title="New project"
          close={() => {
            setProjectError("");
            setCreatingProject(false);
          }}
        >
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              const name = newProjectName.trim();
              if (!name) return;
              setProjectError("");
              try {
                const created = await request("/projects", {
                  method: "POST",
                  body: JSON.stringify({ name }),
                });
                setProjectsList((prev) => [created, ...prev]);
                setProjects((prev) => [created, ...prev]);
                setExpandedProjects((prev) => ({ ...prev, [created.id]: true }));
                setActiveProject(created);
                select(null);
                setCreatingProject(false);
                setNewProjectName("");
                return;
                const design = await request(
                  `/projects/${encodeURIComponent(created.id)}/designs`,
                  {
                    method: "POST",
                    body: JSON.stringify({
                      design_name: name,
                      circuit_type: "analog",
                    }),
                  },
                );
                const newChat = {
                  id: design.id,
                  projectId: created.id,
                  name,
                  messages: [],
                };
                setChats((prev) => [newChat, ...prev]);
                select(newChat);
                setNewProjectName("");
                setCreatingProject(false);
              } catch (err) {
                setProjectError(err.message || "Failed to create project.");
              }
            }}
            style={{ display: "grid", gap: 12 }}
          >
            <input
              type="text"
              placeholder="Project name"
              value={newProjectName}
              onChange={(e) => setNewProjectName(e.target.value)}
              autoFocus
            />
            {projectError && (
              <p role="alert" style={{ color: "var(--red)", fontSize: 13 }}>
                {projectError}
              </p>
            )}
            <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
              <button
                type="button"
                onClick={() => {
                  setProjectError("");
                  setCreatingProject(false);
                }}
              >
                Cancel
              </button>
              <button type="submit" className="primary">
                Create project
              </button>
            </div>
          </form>
        </Modal>
      )}
      {editingProject && (
        <Modal title="Project settings" close={() => setEditingProject(null)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              const name = editingProject.name.trim();
              if (!name) return;
              try {
                const updated = await request(`/projects/${encodeURIComponent(editingProject.id)}`, {
                  method: "PUT",
                  body: JSON.stringify({
                    name,
                    description: editingProject.description,
                  }),
                });
                setProjectsList((prev) =>
                  prev.map((p) => (p.id === updated.id ? updated : p)),
                );
                if (activeProject?.id === updated.id) setActiveProject(updated);
              } catch {
                // Ignore
              }
              setEditingProject(null);
            }}
            style={{ display: "grid", gap: 12 }}
          >
            <label>
              Project name
              <input
                type="text"
                value={editingProject.name}
                onChange={(e) =>
                  setEditingProject({ ...editingProject, name: e.target.value })
                }
                autoFocus
              />
            </label>
            <label>
              Project instructions
              <textarea
                rows={4}
                placeholder="Optional project-specific instructions..."
                value={editingProject.description}
                onChange={(e) =>
                  setEditingProject({ ...editingProject, description: e.target.value })
                }
              />
            </label>
            <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
              <button type="button" onClick={() => setEditingProject(null)}>
                Cancel
              </button>
              <button type="submit" className="primary">
                Save settings
              </button>
            </div>
          </form>
        </Modal>
      )}
      {deletingProject && (
        <Modal title="Delete project?" close={() => setDeletingProject(null)}>
          <p className="muted" style={{ marginBottom: 16 }}>
            Are you sure you want to delete <strong>{deletingProject.name}</strong>? This
            will permanently delete the project and all of its chats and design data.
          </p>
          <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
            <button type="button" onClick={() => setDeletingProject(null)}>
              Cancel
            </button>
            <button
              type="button"
              className="primary"
              style={{ background: "var(--red)", borderColor: "var(--red)", color: "#0c1016" }}
              onClick={async () => {
                const pid = deletingProject.id;
                try {
                  await request(`/projects/${encodeURIComponent(pid)}`, {
                    method: "DELETE",
                  });
                  setDeletingProject(null);
                  setProjectsList((prev) => prev.filter((p) => p.id !== pid));
                  setProjects((prev) => prev.filter((p) => p.id !== pid));
                  setChats((prev) => prev.filter((c) => c.projectId !== pid));
                  if (activeProject?.id === pid) setActiveProject(null);
                  if (active?.projectId === pid) select(null);
                } catch (err) {
                  setDeletingProject(null);
                  setError(err?.message || "Failed to delete project.");
                }
              }}
            >
              Delete project
            </button>
          </div>
        </Modal>
      )}
      {renaming && (
        <Modal title="Rename conversation" close={() => setRenaming(null)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              const nextName = renaming.name.trim();
              if (!nextName) return;
              try {
                await request(`/conversations/${encodeURIComponent(renaming.id)}`, {
                  method: "PATCH",
                  body: JSON.stringify({ name: nextName }),
                });
              } catch {
                // Update local state even if local-only
              }
              setChats((prev) =>
                prev.map((x) => (x.id === renaming.id ? { ...x, name: nextName } : x)),
              );
              setRenaming(null);
            }}
            style={{ display: "grid", gap: 12 }}
          >
            <input
              type="text"
              value={renaming.name}
              onChange={(e) => setRenaming({ ...renaming, name: e.target.value })}
              autoFocus
            />
            <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
              <button type="button" onClick={() => setRenaming(null)}>
                Cancel
              </button>
              <button type="submit" className="primary">
                Save
              </button>
            </div>
          </form>
        </Modal>
      )}
      {moving && (
        <Modal title="Move to project" close={() => setMoving(null)}>
          <p className="muted" style={{ marginBottom: 12 }}>
            Select a destination project for <strong>{moving.name}</strong>:
          </p>
          <div style={{ display: "grid", gap: 8, maxHeight: 260, overflowY: "auto" }}>
            {moving.projectId && projectsList.some((p) => p.id === moving.projectId) && (
              <button
                type="button"
                style={{ justifyContent: "flex-start" }}
                onClick={async () => {
                  const targetId = moving.id;
                  setMoving(null);
                  try {
                    const updated = await request(
                      `/conversations/${encodeURIComponent(targetId)}/move`,
                      {
                        method: "POST",
                        body: JSON.stringify({ project_id: null }),
                      },
                    );
                    setChats((prev) =>
                      prev.map((x) =>
                        x.id === targetId
                          ? { ...x, projectId: updated.projectId }
                          : x,
                      ),
                    );
                  } catch {
                    // Ignore if local-only
                  }
                }}
              >
                <Icon name="chat" size={15} />
                Standalone Chats (No project)
              </button>
            )}
            {projectsList.filter((p) => p.id !== moving.projectId).length === 0 &&
            !moving.projectId ? (
              <p className="muted">No other projects available.</p>
            ) : (
              projectsList
                .filter((p) => p.id !== moving.projectId)
                .map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    style={{ justifyContent: "flex-start" }}
                    onClick={async () => {
                      const targetId = moving.id;
                      setMoving(null);
                      try {
                        const updated = await request(
                          `/conversations/${encodeURIComponent(targetId)}/move`,
                          {
                            method: "POST",
                            body: JSON.stringify({ project_id: p.id }),
                          },
                        );
                        setChats((prev) =>
                          prev.map((x) =>
                            x.id === targetId
                              ? { ...x, projectId: updated.projectId }
                              : x,
                          ),
                        );
                      } catch {
                        // Ignore if local-only
                      }
                    }}
                  >
                    <Icon name="Projects" size={15} />
                    {p.name}
                  </button>
                ))
            )}
          </div>
          <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 14 }}>
            <button type="button" onClick={() => setMoving(null)}>
              Cancel
            </button>
          </div>
        </Modal>
      )}
      {confirmDelete && (
        <Modal title="Delete conversation?" close={() => setConfirmDelete(null)}>
          <p className="muted" style={{ marginBottom: 16 }}>
            Are you sure you want to delete <strong>{confirmDelete.name}</strong>? This action cannot be undone.
          </p>
          <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
            <button type="button" onClick={() => setConfirmDelete(null)}>
              Cancel
            </button>
            <button
              type="button"
              className="primary"
              style={{ background: "var(--red)", borderColor: "var(--red)", color: "#0c1016" }}
              onClick={async () => {
                const targetId = confirmDelete.id;
                setConfirmDelete(null);
                try {
                  await request(`/conversations/${encodeURIComponent(targetId)}`, {
                    method: "DELETE",
                  });
                } catch {
                  // Remove from UI even if local-only
                }
                setChats((prev) => {
                  const nextList = prev.filter((x) => x.id !== targetId);
                  try {
                    localStorage[cache] = JSON.stringify(nextList);
                    const legacyList = JSON.parse(localStorage[key] || "[]");
                    localStorage[key] = JSON.stringify(
                      legacyList.filter((x) => x.id !== targetId),
                    );
                  } catch {
                    // Ignore storage errors
                  }
                  return nextList;
                });
                if (id === targetId) {
                  sessionStorage.removeItem("circuitLabDesignId");
                  localStorage.removeItem(last);
                  const next = chats.find((x) => x.id !== targetId);
                  if (next) select(next);
                }
              }}
            >
              Delete
            </button>
          </div>
        </Modal>
      )}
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
