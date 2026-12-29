import { useState, useRef, useEffect } from "react";
import { Header, Icon } from "./ui";
import {
  projects,
  seed,
  parseDesign,
  compose,
  clearThread,
  isEqualizer,
  ctleExample,
  eqAnswer,
  readEQ,
  eqSummary,
} from "./design";
const example =
  "Design a two-stage op-amp with a 1.8 V supply, 2 pF load, 60 dB gain, 10 MHz bandwidth, 60° phase margin and 1 mW maximum power.";

function analyze(thread) {
  const values = {
    spec: Array(6).fill(null),
    sizes: Array(7).fill(null),
    cc: null,
    length: null,
  };
  const names = [
    "Supply",
    "Load CL",
    "DC gain",
    "Bandwidth",
    "Phase margin",
    "Power limit",
    "Cc",
    "Channel length",
    ...seed().sizes.map((_, j) => "M" + (j + 1)),
  ];
  const suffix = [
    "V",
    "pF",
    "dB",
    "MHz",
    "°",
    "mW",
    "pF",
    ...Array(8).fill("µm"),
  ];
  const flat = (d) => [...d.spec, d.cc, d.length, ...d.sizes];
  const fmt = (v, j) => names[j] + " " + v + " " + suffix[j];

  const messages = [];
  let transcript = "";
  for (const msg of thread) {
    if (isEqualizer(msg) && /gpdk/i.test(msg)) transcript = "";
    transcript += msg + "\n";
    if (isEqualizer(transcript)) {
      messages.push(eqAnswer(transcript));
      continue;
    }
    const parsed = parseDesign(msg),
      changes = flat(parsed)
        .map((v, j) => (v ? fmt(v, j) : ""))
        .filter(Boolean);
    for (const k of ["spec", "sizes"])
      values[k] = values[k].map((v, j) => parsed[k][j] ?? v);
    for (const k of ["cc", "length"]) if (parsed[k]) values[k] = parsed[k];
    const next = values.spec.findIndex((v) => !v);
    const hint = [
      "What supply voltage should I use? Try “1.8 V”.",
      "What load should I use? Try “CL = 2 pF”.",
      "What gain do you need in dB?",
      "What unity-gain bandwidth do you need in MHz?",
      "What phase margin do you need in degrees?",
      "What power limit do you need in mW?",
    ][next];
    let answer = changes.length
      ? "Updated " +
        changes.join(" · ") +
        ".\n" +
        (hint ||
          "All six targets are set. Add transistor widths or a Miller capacitor value, or review the full prompt.")
      : "I couldn’t find a supported value. Include the unit, for example “gain 65 dB”, “M1 = 22 µm” or “Cc = 1.5 pF”.";
    if (!changes.length && /summary|summari|targets|values/i.test(msg))
      answer =
        flat(values)
          .map((v, j) => (v ? fmt(v, j) : ""))
          .filter(Boolean)
          .join(" · ") ||
        "No values yet. Start with a supply voltage or a gain target.";
    messages.push(answer);
  }

  return { messages, values, transcript };
}
export function Chat() {
  const [thread, setThread] = useState(() =>
    JSON.parse(sessionStorage.viraThread || "[]"),
  );
  const [message, setMessage] = useState(
    () =>
      ({ "?example=ctle": ctleExample, "?example=opamp": example })[
        location.search
      ] || "",
  );
  const box = useRef(),
    log = useRef();
  const { values, messages, transcript } = analyze(thread);
  useEffect(() => {
    history.replaceState(null, "", location.pathname);
  }, []);
  useEffect(() => {
    log.current.scrollTop = log.current.scrollHeight;
    box.current.focus();
  }, [thread]);
  function reset() {
    if (
      thread.length &&
      !confirm("Start a new chat and clear this conversation?")
    )
      return;
    clearThread();
    setThread([]);
    setMessage("");
  }
  function review() {
    let brief = transcript.trim();
    if (sessionStorage.viraBrief !== brief)
      sessionStorage.removeItem("viraDraft");
    sessionStorage.viraBrief = brief;
    sessionStorage.viraValues = JSON.stringify(values);
    location.assign("requirements.html");
  }
  function send(e) {
    e.preventDefault();
    if (!message.trim()) return;
    const next = [...thread, message.trim()];
    sessionStorage.viraThread = JSON.stringify(next);
    setThread(next);
    setMessage("");
  }
  return (
    <>
      <Header reset={reset} />
      <main id="app">
        <div className="threadTitle row">
          <div>
            <a href="./" className="back">
              ← Home
            </a>
            <h1>Design chat</h1>
          </div>
          <span className="sub">Analog IC design</span>
        </div>
        <section
          ref={log}
          id="dialogue"
          role="log"
          aria-label="Circuit conversation"
        >
          <Reply text="What would you like to design? Describe your op-amp or differential CTLE. Include the process, operating point and verification goals." />
          {thread.flatMap((m, j) => [
            <article key={"q" + j} className="mine">
              <p>{m}</p>
            </article>,
            <Reply key={"a" + j} text={messages[j]} />,
          ])}
        </section>
        <div className="chatDock">
          <div className="row" id="actions">
            {thread.length ? (
              <>
                <small>
                  {isEqualizer(transcript)
                    ? "Differential CTLE · Architecture preview"
                    : values.spec.filter(Boolean).length +
                      " of 6 targets specified · Missing values use demo defaults"}
                </small>
                <button id="reviewChat" className="link" onClick={review}>
                  Review design prompt →
                </button>
              </>
            ) : (
              ["an op-amp", "a CTLE"].map((k, j) => (
                <button
                  key={k}
                  id={j ? "eqSample" : "sample"}
                  className="chip"
                  onClick={() => {
                    setMessage(j ? ctleExample : example);
                    box.current.focus();
                  }}
                >
                  Try {k} example
                </button>
              ))
            )}
          </div>
          <form className="in flex" id="write" onSubmit={send}>
            <textarea
              ref={box}
              id="message"
              placeholder="Describe your circuit or change a value…"
              aria-label="Message design assistant"
              rows="2"
              maxLength="3000"
              required
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  e.currentTarget.form.requestSubmit();
                }
              }}
            />
            <button aria-label="Send message" className="circle primary">
              <Icon name="send" />
            </button>
          </form>
          <div className="row sub">
            <span>Scripted demo · Check values before simulation</span>
            <span>Shift + Enter for a new line</span>
          </div>
        </div>
      </main>
    </>
  );
}
function Reply({ text }) {
  return (
    <article>
      <span className="mark">
        <Icon name="spark" />
      </span>
      <div>
        <b>Circuit Lab</b>
        <p>{text}</p>
      </div>
    </article>
  );
}
function validate(text, parsed, d) {
  const design = parseDesign(text);
  const names = [
    "supply",
    "CL",
    "gain",
    "bandwidth",
    "phase margin",
    "power",
    "Cc",
    "channel length",
    ...d.sizes.map((_, j) => "M" + (j + 1)),
  ];
  const values = (x) => [...x.spec, x.cc, x.length, ...x.sizes];
  const missing = names.filter((_, j) => !values(design)[j]);
  const defaults = names.filter(
    (_, j) => !values(parsed)[j] && values(design)[j] === values(d)[j],
  );
  if (!/180\s*nm\b/i.test(text))
    missing.push("180 nm process (fixed for this demo)");

  return {
    design,
    invalid: !!missing.length,
    feedback: missing.length
      ? "Check the value and unit for " + missing.join(", ") + "."
      : defaults.length
        ? "Demo defaults used for " + defaults.join(", ") + "."
        : "All component values and targets detected.",
  };
}
export function Review() {
  const str = sessionStorage.viraBrief,
    eq = isEqualizer(str);
  const parsed = sessionStorage.viraValues
      ? JSON.parse(sessionStorage.viraValues)
      : parseDesign(str),
    base = seed(),
    d = {
      ...base,
      spec: base.spec.map((v, j) => parsed.spec[j] || v),
      sizes: base.sizes.map((v, j) => parsed.sizes[j] || v),
      cc: parsed.cc || base.cc,
      length: parsed.length || 0.5,
    };

  const initial = eq ? str : compose(d);
  const [text, set] = useState(sessionStorage.viraDraft ?? initial);
  function change(v) {
    sessionStorage.viraDraft = v;
    set(v);
  }
  const { design, invalid, feedback } = eq
    ? {
        invalid: !isEqualizer(text),
        feedback: isEqualizer(text)
          ? eqSummary(readEQ(text))
          : "Keep CTLE in the prompt to use this preview.",
      }
    : validate(text, parsed, d);
  function create() {
    const list = projects();
    list.unshift(
      eq
        ? {
            name: "Differential CTLE",
            rev: 1,
            eq: readEQ(text),
            brief: text.trim(),
            approved: false,
          }
        : {
            ...base,
            ...design,
            name: "Two-stage op-amp " + (list.length + 1),
            originalBrief: str,
            brief: text,
            data: null,
            approved: false,
          },
    );
    localStorage.viraDemo = JSON.stringify(list);
    localStorage.viraCurrent = "0";
    clearThread();
    location.replace("./#studio");
  }
  return (
    <>
      <Header />
      <main id="app" className="review">
        <a href="chat.html" className="back">
          ← Back to chat
        </a>
        <h1>Review your {eq ? "CTLE" : "design"} prompt</h1>
        <p className="muted">
          {eq
            ? "Check the I/O rating, operating voltages and bandwidth target before continuing."
            : "Edit the values directly in the prompt. Keep the component names and units so the studio can read them."}
        </p>
        <section className="card promptCard">
          <div className="row">
            <label htmlFor="designText" className="eyebrow">
              {eq ? "DIFFERENTIAL CTLE" : "CIRCUIT PROMPT"}
            </label>
            <button
              className="link"
              id="resetPrompt"
              onClick={() => change(initial)}
            >
              Reset prompt
            </button>
          </div>
          <textarea
            id="designText"
            spellCheck={false}
            aria-describedby="feedback"
            value={text}
            onChange={(e) => change(e.target.value)}
          />
          <div
            id="feedback"
            aria-live="polite"
            className={invalid ? "fail" : "muted"}
          >
            {feedback}
          </div>
          <div className="row">
            {eq ? (
              <small>Architecture preview · No PDK connected</small>
            ) : (
              <details>
                <summary>Original brief</summary>
                <p className="quote">{str}</p>
              </details>
            )}
            <button
              className="primary"
              id="continueDesign"
              disabled={invalid}
              onClick={create}
            >
              Continue to Design Studio →
            </button>
          </div>
        </section>
      </main>
    </>
  );
}
