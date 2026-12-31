import { useState, useEffect } from "react";
import { request } from "../../api";
import { Icon } from "../../ui";

const SUGGESTIONS = [
  "Explain Circuit",
  "Explain Components",
  "Check Connectivity",
  "Explain Netlist",
  "Check Design Targets",
  "Suggest Improvements",
];

function buildLocalReply(prompt, { spec, architecture, revision }) {
  const q = prompt.toLowerCase();
  const devices = architecture?.devices || [];
  const tech = architecture?.technology || "Generic PDK";
  const name = spec?.name || spec?.circuit_type || "this circuit";

  if (q.includes("component")) {
    const summary = devices
      .slice(0, 8)
      .map((d) => `${d.id} (${d.model || d.type || "Device"})`)
      .join(", ");
    return `${name} (Rev ${revision}) contains ${devices.length} devices in ${tech}: ${summary}${devices.length > 8 ? ", ..." : ""}.`;
  }
  if (q.includes("connectivity")) {
    const nodes = new Set();
    devices.forEach((d) =>
      Object.values(d.pins || {}).forEach((n) => nodes.add(n)),
    );
    return `Connectivity for Rev ${revision} spans ${nodes.size} unique nodes across ${devices.length} devices. Click any node or device in the Connectivity panel below to highlight it on the schematic.`;
  }
  if (q.includes("netlist")) {
    const lines = (architecture?.netlist || "").split("\n").length;
    return `The approved SPICE netlist for Rev ${revision} has ${lines} lines targeting ${tech}. Switch to the Netlist tab to inspect, search, copy, or download the .cir file.`;
  }
  if (q.includes("target")) {
    const keys = Object.keys(architecture?.targets || {});
    return keys.length
      ? `Rev ${revision} defines ${keys.length} design target(s): ${keys.join(", ")}. Simulation results are not yet verified for this revision.`
      : `Design targets are derived from your approved specification. Run Simulation to verify electrical performance.`;
  }
  if (q.includes("improve")) {
    return `For ${name} (Rev ${revision}), consider running pre-layout simulation first to establish baseline metrics, then check device sizing and load capacitance margins.`;
  }
  return `${name} (Rev ${revision}, ${tech}) is loaded with ${devices.length} devices. You can inspect the schematic, netlist, components, and connectivity on the left, or click Run Simulation to verify performance.`;
}

export default function StudioCopilot({
  spec,
  architecture,
  revision,
  onRunSimulation,
  simulation,
}) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");

  const sid = simulation?.id;
  useEffect(() => {
    let active = true;
    let saved = [];
    const key = "circuitLabStudioChat:" + location.search + ":" + revision;
    try {
      saved = JSON.parse(sessionStorage.getItem(key) || "[]");
    } catch {}
    setMessages(saved);
    if (sid)
      request("/simulations/" + sid + "/discussion")
        .then((rows) => {
          if (active) setMessages([...saved, ...rows]);
        })
        .catch(() => {});
    return () => {
      active = false;
    };
  }, [sid, revision]);
  async function send(text) {
    const q = (text ?? input).trim();
    if (!q) return;
    if (
      /^(?:run(?: the)? simulation|simulate(?: this circuit)?|rerun simulation)[.!]?$/i.test(
        q,
      )
    ) {
      setInput("");
      onRunSimulation();
      return;
    }
    if (sid) {
      setInput("");
      setMessages((prev) => [...prev, { role: "user", text: q }]);
      try {
        const response = await request("/simulations/" + sid + "/discussion", {
          method: "POST",
          body: JSON.stringify({ question: q }),
        });
        setMessages((prev) => [
          ...prev,
          { role: "assistant", text: response.answer },
        ]);
      } catch (e) {
        setMessages((prev) => [
          ...prev,
          { role: "assistant", text: e.message },
        ]);
      }
      return;
    }
    const reply = buildLocalReply(q, { spec, architecture, revision });
    setMessages((prev) => {
      const updated = [
        ...prev,
        { role: "user", text: q },
        { role: "assistant", text: reply },
      ];
      sessionStorage.setItem(
        "circuitLabStudioChat:" + location.search + ":" + revision,
        JSON.stringify(updated),
      );
      return updated;
    });
    if (text == null) setInput("");
  }

  return (
    <aside className="ds-copilot" aria-label="AI Copilot">
      <div className="ds-section-head">
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Icon name="spark" size={16} />
          <h2 className="ds-section-title">AI Copilot</h2>
        </div>
        <button
          type="button"
          className="ds-icon-btn"
          onClick={() => {
            sessionStorage.removeItem(
              "circuitLabStudioChat:" + location.search + ":" + revision,
            );
            setMessages([]);
          }}
        >
          New Chat
        </button>
      </div>

      <div className="ds-copilot-body">
        <div className="ds-summary-box">
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              marginBottom: 4,
            }}
          >
            <strong>Rev {revision}</strong>
            <span className="ds-badge">
              {architecture?.technology || "PDK"}
            </span>
          </div>
          <div className="muted">
            {spec?.name || spec?.circuit_type || "Approved Circuit"} ·{" "}
            {architecture?.devices?.length ?? 0} devices
          </div>
        </div>

        <div className="ds-next-card">
          <strong>Next Step</strong>
          <p className="muted" style={{ marginTop: 4, marginBottom: 8 }}>
            Verify pre-layout electrical performance against your design
            targets.
          </p>
          <button
            type="button"
            className="primary"
            style={{ width: "100%" }}
            onClick={onRunSimulation}
          >
            <Icon name="play" size={14} /> Run Simulation
          </button>
        </div>

        <div>
          <div className="muted" style={{ fontSize: 12, marginBottom: 6 }}>
            Suggested actions
          </div>
          <div className="ds-chips">
            {SUGGESTIONS.map((s) => (
              <button
                key={s}
                type="button"
                className="ds-chip"
                onClick={() => send(s)}
              >
                {s}
              </button>
            ))}
          </div>
        </div>

        {simulation?.events?.map((event, i) => (
          <div key={i} className="ds-msg assistant">
            {event}
          </div>
        ))}
        {messages.length > 0 && (
          <div className="ds-chat-log">
            {messages.map((m, i) => (
              <div key={i} className={`ds-msg ${m.role}`}>
                {m.text}
              </div>
            ))}
          </div>
        )}
      </div>

      <form
        className="ds-copilot-input"
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
      >
        <input
          type="text"
          placeholder="Ask about this circuit..."
          aria-label="Ask AI Copilot"
          value={input}
          onChange={(e) => setInput(e.target.value)}
        />
        <button type="submit" className="primary" aria-label="Send">
          <Icon name="send" size={15} />
        </button>
      </form>
    </aside>
  );
}
