import { useRef, useState, useLayoutEffect } from "react";
import { Icon, Button } from "./ui";
import { labels, units } from "./design";
export default function Copilot({ p, update, go, show, f, target }) {
  const [question, set] = useState("");
  const file = useRef(),
    log = useRef();
  useLayoutEffect(() => {
    log.current.scrollTop = log.current.scrollHeight;
  }, [p.chat]);
  function ask(a) {
    if (!a.trim()) return;
    let b = /^Attached/.test(a)
      ? "Only the file name is recorded in this demo. Enter the targets manually."
      : /target|gain|phase|power|bandwidth|result/i.test(a)
        ? p.data
          ? labels
              .map(
                (l, j) =>
                  l + " " + p.data[j] + " " + units[j] + " (" + target(j) + ")",
              )
              .join(" · ")
          : "No current results for revision " + p.rev + "."
        : /optimi|improve/i.test(a)
          ? "Review M1 and M2 together to keep the input pair matched. Changes to Cc affect bandwidth and stability. Recheck all four targets."
          : /circuit|explain|stage|transistor|M[1-7]/i.test(a)
            ? "M1 and M2 form the differential input pair. M3 and M4 form the mirror load. M5 sets the tail current. M6 and M7 form the output stage. Cc provides Miller compensation."
            : "This demo supports circuit explanations, design targets and optimisation guidance. Try “Explain circuit”.";
    update({ ...p, chat: [...p.chat, [a, b]] });
    set("");
  }
  const msg = !p.approved
    ? "Review the two-stage architecture before starting the demo."
    : !p.data
      ? "This revision has no current results. Run the sample simulation to review the design."
      : f.length
        ? "The latest run meets " +
          (4 - f.length) +
          " of 4 targets. " +
          f.join(", ") +
          " " +
          (f.length === 1 ? "needs" : "need") +
          " attention."
        : "All four targets pass in this example. Review the pre-layout results before continuing.";
  return (
    <aside className="card cop">
      <div className="row">
        <h2 className="flex">
          <span className="spark">
            <Icon name="spark" size={25} />
          </span>{" "}
          AI Copilot
        </h2>
        <button className="link" onClick={() => update({ ...p, chat: [] })}>
          New chat
        </button>
      </div>
      <div className="line" />
      <div className="messages" ref={log}>
        <div className="sub">DESIGN REVIEW · REV {p.rev}</div>
        <p>{msg}</p>
        <div className="suggest in">
          <h3 className="spark flex">
            <Icon name="sliders" size={17} />
            {p.data && f.length ? "Suggested optimisation" : "Next step"}
          </h3>
          <p>
            {!p.approved
              ? "Compare topology options and approve a starting point."
              : !p.data
                ? "Check the netlist and review the sample run settings."
                : f.length
                  ? "Review the input pair size and Miller capacitor to improve gain and stability."
                  : "Inspect the gain curve and export your report."}
          </p>
          {!p.approved ? (
            <button
              className="wide"
              onClick={() => show("Architecture review")}
            >
              Review architecture →
            </button>
          ) : p.data && f.length ? (
            <button
              className="wide"
              onClick={() => show("Review proposed changes")}
            >
              Review changes →
            </button>
          ) : (
            <button className="wide" onClick={() => go("Simulation")}>
              View simulation →
            </button>
          )}
        </div>
        {p.chat.flatMap(([a, b], j) => [
          <p className="you" key={"a" + j}>
            {a}
          </p>,
          <p key={"b" + j}>{b}</p>,
        ])}
      </div>
      <div className="flex wrap">
        {["Explain circuit", "Check targets"].map((k) => (
          <button key={k} className="chip" onClick={() => ask(k)}>
            {k}
          </button>
        ))}
      </div>
      <div className="composer in">
        <textarea
          id="q"
          placeholder="Ask about this design…"
          aria-label="Message Copilot"
          value={question}
          onChange={(e) => set(e.target.value)}
          onKeyDown={(e) => {
            if (
              e.key === "Enter" &&
              !e.shiftKey &&
              !e.nativeEvent.isComposing
            ) {
              e.preventDefault();
              ask(question);
            }
          }}
        />
        <div className="row">
          <Button
            icon="clip"
            label="Attach reference"
            className="plain"
            onClick={() => file.current.click()}
          />
          <input
            hidden
            ref={file}
            id="attach"
            type="file"
            onChange={(e) => {
              if (e.target.files.length)
                ask("Attached file • " + e.target.files[0].name);
              e.target.value = "";
            }}
          />
          <span className="sub">Demo Copilot</span>
          <Button
            icon="send"
            label="Send"
            className="primary"
            onClick={() => ask(question)}
          />
        </div>
      </div>
    </aside>
  );
}
