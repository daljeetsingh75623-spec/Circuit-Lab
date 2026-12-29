export const labels = ["DC gain", "Unity-gain BW", "Phase margin", "Power"],
  units = ["dB", "MHz", "°", "mW"],
  keys = [
    "Supply (V)",
    "Load (pF)",
    "Minimum gain (dB)",
    "Minimum UGB (MHz)",
    "Minimum phase margin (°)",
    "Maximum power (mW)",
  ];
export const seed = () => ({
  name: "Low-power op-amp",
  spec: [1.8, 2, 60, 10, 60, 1],
  sizes: [20, 20, 40, 40, 12, 80, 24],
  cc: 1.5,
  rev: 1,
  data: [55, 8, 52, 0.8],
  history: [],
  approved: true,
  chat: [],
});
export function net(p) {
  return (
    "* " +
    p.name +
    " / Rev " +
    p.rev +
    " / illustrative only\n.subckt amp inp inn out vb vdd vss\n" +
    [
      "n1 inp tail vss",
      "n2 inn tail vss",
      "n1 n1 vdd vdd",
      "n2 n1 vdd vdd",
      "tail vb vss vss",
      "out n2 vdd vdd",
      "out vb vss vss",
    ]
      .map(
        (s, j) =>
          "M" +
          (j + 1) +
          " " +
          s +
          " " +
          ([2, 3, 5].includes(j) ? "pch" : "nch") +
          " W=" +
          p.sizes[j] +
          "u L=" +
          (p.length || 0.5) +
          "u",
      )
      .join("\n") +
    "\nCc n2 out " +
    p.cc +
    "p\n.ends amp\n* External load " +
    p.spec[1] +
    " pF"
  );
}
export function parseDesign(text) {
  const num = "(\\d*\\.?\\d+)\\s*";
  function read(pattern) {
    let m = text.match(new RegExp(pattern, "i"));
    return m && Number(m[1]) > 0 && Number.isFinite(+m[1]) ? +m[1] : null;
  }
  const value = (unit) => read(num + unit + "\\b");
  const cap =
    "(?:cc\\b|miller(?: compensation)? capacitor|compensation capacitance|compensation capacitor)";
  const named = (label, unit) =>
    read(label + "[^0-9,;\\n]{0,25}" + num + unit + "\\b") ||
    read(num + unit + "\\s+" + label);
  const cc = named(cap, "pf");
  const load =
    named("(?:cl\\b|load(?: capacitance)?)", "pf") ||
    (!cc ? value("pf") : null);
  const spec = [
    value("v"),
    load,
    value("db"),
    value("mhz"),
    read(num + "(?:°|deg)"),
    value("mw"),
  ];
  const sizes = Array.from({ length: 7 }, (_, j) =>
    named("\\bM" + (j + 1) + "\\b", "[µμu]m"),
  );
  const length = named("(?:channel length|length|\\bL\\b)", "[µμu]m");
  return { spec, sizes, length, cc };
}
export function compose(d) {
  const [supply, load, gain, bw, phase, power] = d.spec;
  return `Design a two-stage op-amp in 180 nm CMOS with a ${supply} V supply. Use a load capacitor CL of ${load} pF and a Miller capacitor Cc of ${d.cc} pF.

Target at least ${gain} dB DC gain, ${bw} MHz unity-gain bandwidth and ${phase}° phase margin. Limit power to ${power} mW.

Set the channel length to ${d.length || 0.5} µm for all transistors. Use these widths:
Input pair (NMOS) — M1 = ${d.sizes[0]} µm, M2 = ${d.sizes[1]} µm.
Current mirror (PMOS) — M3 = ${d.sizes[2]} µm, M4 = ${d.sizes[3]} µm.
Tail current source (NMOS) — M5 = ${d.sizes[4]} µm.
Output stage — M6 (PMOS) = ${d.sizes[5]} µm, M7 (NMOS) = ${d.sizes[6]} µm.`;
}
export const ctleExample = `Create a 2V I/O Differential CTLE in gpdk045 with sub-cells transmission gate and CMFB OTA, GBWP=100k
Architecture: PMOS input pair with resistive source degeneration and eqON-switchable degeneration caps for peaking, resistive output loads, and a CMFB loop regulating output common-mode to vCM
Key operating point: supply 1.1 V, common-mode 0.55 V
Verification: Schematic testbench with differential AC drive, plus an ADE Maestro setup running AC and transient tests`;
export function isEqualizer(s) {
  return /\bCTLE\b|continuous[- ]time linear equalizer/i.test(s);
}
export function readEQ(s) {
  const last = (re) => [...s.matchAll(re)].at(-1)?.[1];
  const volt = (label) => {
    let found = [
      ...s.matchAll(
        new RegExp(
          "(?:" +
            label +
            ")\\b(?:\\s+(?:voltage|rating|to|of|is|at|=|:))*[ \\t:=]*(\\d*\\.?\\d+)\\s*V\\b",
          "gi",
        ),
      ),
    ];
    return (
      found.at(-1)?.[1] ||
      last(new RegExp("(\\d*\\.?\\d+)\\s*V\\s*(?:" + label + ")\\b", "gi"))
    );
  };
  const gb = [
    ...s.matchAll(
      /\b(?:gbwp?|gain[- ]bandwidth product)\s*(?:is|of|to|=|:)?\s*(\d*\.?\d+)\s*([kmg]?)\s*(?:hz)?\b/gi,
    ),
  ].at(-1);
  const resistance = last(
    /(?:rload|rl|output loads?|load resistance)\s*(?:of|is|to|=|:)?\s*(\d*\.?\d+\s*[km]?\s*(?:ohms?|Ω|k\b))/gi,
  );
  return {
    process: last(/\b(gpdk\d+)\b/gi),
    io: volt("I\\s*\\/?\\s*O"),
    supply: volt("supply|VDD"),
    cm: volt("common[- ]mode|vCM"),
    gb: gb
      ? gb[1] +
        " " +
        { k: "k", m: "M", g: "G", "": "" }[gb[2].toLowerCase()] +
        "Hz"
      : null,
    resistance,
  };
}
export function eqFields(d) {
  return [
    ["Process", d.process],
    ["I/O rating", d.io && d.io + " V"],
    ["Supply", d.supply && d.supply + " V"],
    ["vCM", d.cm && d.cm + " V"],
    ["GBWP", d.gb],
    ["Output load", d.resistance || "Resistive · TBD"],
  ];
}
export function eqSummary(d) {
  return eqFields(d)
    .map(([k, v]) => k + " " + (v || "unspecified"))
    .join(" · ");
}
export function eqAnswer(text) {
  const d = readEQ(text);
  const scope = text
    .split("\n")
    .slice(1)
    .filter((t) =>
      /^(?:the )?(?:cmfb(?: ota)?|ctle(?: signal path)?)[. ]*$/i.test(t.trim()),
    )
    .at(-1);
  return (
    "Differential CTLE · " +
    eqSummary(d) +
    "\n\n" +
    (d.supply ? "" : "What is the supply voltage (VDD)? ") +
    (d.resistance
      ? ""
      : "The output resistors are unsized. You can leave them open for design review. ") +
    (scope
      ? "GBWP scope recorded as " + scope + "."
      : d.gb &&
          !/gbwp?\s+(?:for|applies to)\s+(?:the )?(?:cmfb|ctle)/i.test(text)
        ? "Does the " +
          d.gb +
          " GBWP target apply to the CMFB OTA or the CTLE signal path?"
        : "Review the design prompt to continue.")
  );
}
export function eqTestPlan(p) {
  const d = p.eq;
  return [
    [
      "Schematic testbench",
      "Drive VIN+ and VIN− around " +
        (d.cm ? d.cm + " V" : "the input common-mode") +
        " with equal and opposite signals. Connect VDD to " +
        (d.supply ? d.supply + " V" : "the specified supply") +
        ". Set the CMFB reference to vCM. Check the DC operating point before AC analysis.",
    ],
    [
      "AC · eqON off and on",
      "Use AC magnitudes of 0.5 V with phases 0° and 180° for a normalized 1 V differential small-signal input. Plot 20 log₁₀ |(VOUT+ − VOUT−)/(VIN+ − VIN−)| versus frequency. Compare low-frequency gain, peak gain and peak frequency for both states.",
    ],
    [
      "Transient · eqON off and on",
      "Apply a balanced differential step within the input range. Compare differential output, overshoot and settling. Plot (VOUT+ + VOUT−)/2 against vCM. Set amplitude, edge time and duration before running.",
    ],
    [
      "Before running Maestro",
      "Confirm the GBWP measurement scope. Select validated device models and dimensions. Set the bias, degeneration network, resistive loads, sweep range and transient stimulus. Check terminal limits with the PDK.",
    ],
  ];
}

export function projects() {
  return JSON.parse(localStorage.viraDemo || "null") || [seed()];
}
export function clearThread() {
  for (const k of ["viraThread", "viraBrief", "viraValues", "viraDraft"])
    sessionStorage.removeItem(k);
}
export function download(name, content, type = "application/json") {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(
      [
        type === "application/json"
          ? JSON.stringify(content, null, 2)
          : content,
      ],
      { type },
    ),
  );
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}
