import { useState, useEffect } from "react";
import { Header } from "../../ui";
import { request } from "../../api";
import StudioHeader from "./StudioHeader";
import StudioWorkspace from "./StudioWorkspace";
import ArchitectureDrawer from "./ArchitectureDrawer";
import useSimulation from "../simulation/useSimulation";
import SimulationPage from "../simulation/SimulationPage";
import ReportsPage from "../reports/ReportsPage";
import "./studio.css";

const HASH_TO_PAGE = {
  "#simulation": "Simulation",
  "#reports": "Reports",
  "#studio": "Design Studio",
};

export default function DesignStudio({ id }) {
  const sim = useSimulation(id);
  function simulate(settings) {
    handleNav("Simulation");
    sim.start(settings);
  }
  const [run, setRun] = useState(null);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(1);
  const [available, setAvailable] = useState([]);
  const [archOpen, setArchOpen] = useState(false);
  const [activePage, setActivePage] = useState(
    () => HASH_TO_PAGE[location.hash] || "Design Studio",
  );

  useEffect(() => {
    request("/workflows/" + encodeURIComponent(id))
      .then((r) => {
        if (!r.approved_at) throw Error("Engineer approval required.");
        setRun(r);
        setRevision(r.revision || 1);
        request("/designs/" + r.conversation_id + "/simulation-revisions")
          .then(setAvailable)
          .catch((e) => setError(e.message));
      })
      .catch((e) => setError(e.message));
  }, [id]);

  useEffect(() => {
    function onHashChange() {
      if (HASH_TO_PAGE[location.hash]) {
        setActivePage(HASH_TO_PAGE[location.hash]);
      }
    }
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  function openRevision(number) {
    const selected = available.find((r) => r.revision === number);
    if (selected) location.assign("?approved=" + selected.id + location.hash);
  }
  function handleNav(page) {
    if (page === "More") location.assign("chat.html");
    else if (page === "Home") location.assign("./");
    else if (page === "Projects") location.assign("./#projects");
    else {
      setActivePage(page);
      const hash =
        page === "Simulation"
          ? "#simulation"
          : page === "Reports"
            ? "#reports"
            : "#studio";
      history.replaceState(
        null,
        "",
        location.pathname + location.search + hash,
      );
    }
  }

  const spec = run?.spec || {};
  const architecture = run?.stages?.[3]?.output || {};
  const pdkReport = run?.stages?.[2]?.output || {};
  const circuitName = spec.name || spec.circuit_type || "Circuit Design";
  const supply =
    spec.parameters?.supply_voltage?.original ||
    spec.parameters?.vdd?.original ||
    "";
  const metaParts = [
    spec.circuit_type,
    architecture.technology,
    supply,
    architecture.devices?.length
      ? `${architecture.devices.length} devices`
      : "",
  ].filter(Boolean);

  return (
    <>
      <Header page={activePage} go={handleNav} />
      <main id="app">
        {error ? (
          <p role="alert">{error}</p>
        ) : !run ? (
          <p>Loading approved revision…</p>
        ) : activePage === "Simulation" ? (
          <SimulationPage
            sim={sim}
            run={run}
            spec={spec}
            architecture={architecture}
            revision={revision}
            revisions={
              available.length
                ? available.map((r) => r.revision)
                : [run.revision || 1]
            }
            onRevisionChange={openRevision}
            metaLine={metaParts.join(" · ")}
            onBackToChat={() =>
              location.assign("chat.html?conversation=" + run.conversation_id)
            }
            onOpenArchitecture={() => setArchOpen(true)}
          />
        ) : activePage === "Reports" ? (
          <ReportsPage
            sim={sim}
            run={run}
            spec={spec}
            architecture={architecture}
            pdkReport={pdkReport}
            revision={revision}
            revisions={
              available.length
                ? available.map((r) => r.revision)
                : [run.revision || 1]
            }
            onRevisionChange={openRevision}
            metaLine={metaParts.join(" · ")}
            onBackToChat={() =>
              location.assign("chat.html?conversation=" + run.conversation_id)
            }
            onOpenArchitecture={() => setArchOpen(true)}
            onRunSimulation={() => simulate()}
          />
        ) : (
          <section
            className="ds-page"
            id="Design Studio"
            aria-label="Design Studio"
          >
            <StudioHeader
              circuitName={circuitName}
              revision={revision}
              revisions={
                available.length
                  ? available.map((r) => r.revision)
                  : [run.revision || 1]
              }
              onRevisionChange={openRevision}
              metaLine={metaParts.join(" · ")}
              onBackToChat={() =>
                location.assign("chat.html?conversation=" + run.conversation_id)
              }
              onOpenArchitecture={() => setArchOpen(true)}
              onRunSimulation={() => simulate()}
            />
            <StudioWorkspace
                simulation={sim.result}
              spec={spec}
              architecture={architecture}
              revision={revision}
              onRunSimulation={() => simulate()}
            />
          </section>
        )}

        <ArchitectureDrawer
          open={archOpen}
          onClose={() => setArchOpen(false)}
          spec={spec}
          architecture={architecture}
          revision={revision}
        />
      </main>
    </>
  );
}
