import { isEqualizer, parseDesign, projects, readEQ, seed } from "./design";

import { circuitFamily } from "./circuitMatches";

export function localRequirements(message, previous) {
  const raw_prompt = [message, previous?.raw_prompt].filter(Boolean).join("\n");
  const { spec } = parseDesign(raw_prompt);
  const circuit_type = circuitFamily(raw_prompt);
  const supply =
    readEQ(message).supply ||
    previous?.supply_voltage?.split(" ")[0] ||
    spec[0];
  return {
    raw_prompt,
    circuit_type,
    electrical_specifications: [
      { name: "Load Capacitance", value: spec[1], unit: "pF" },
      { name: "Power Consumption", value: spec[5], unit: "mW" },
      { name: "DC Gain", value: spec[2], unit: "dB" },
      { name: "GBWP", value: spec[3], unit: "MHz" },
    ].filter((s) => s.value != null),
    supply_voltage: supply ? supply + " V" : null,
    missing_parameters: [
      !supply && "supply_voltage",
      !spec[1] && "load_capacitance",
      !spec[5] && "power_budget",
      !/pvt|corner/i.test(raw_prompt) && "pvt_corners",
    ].filter(Boolean),
  };
}

export function openStudio(thread, requirements) {
  const list = projects();
  const brief =
    requirements.raw_prompt ||
    thread.messages
      .filter((m) => m.role === "user")
      .map((m) => m.text)
      .reverse()
      .join("\n");
  const index = list.findIndex(
    (p) =>
      p.designId === thread.id &&
      p.brief === brief &&
      p.architecture?.approved_at === thread.arch.approved_at,
  );
  if (index < 0) {
    const base = seed();
    const parsed = parseDesign(brief);
    const supply = parseFloat(requirements.supply_voltage);
    if (supply) parsed.spec[0] = supply;
    for (const {
      name,
      value,
      unit,
    } of requirements.electrical_specifications || []) {
      const factor = {
        "Load Capacitance": [1, { pf: 1, ff: 0.001, nf: 1000 }],
        "Power Consumption": [5, { mw: 1, uw: 0.001, w: 1000 }],
        GBWP: [3, { mhz: 1, ghz: 1000, khz: 0.001, hz: 0.000001 }],
        "DC Gain": [2, { db: 1 }],
      }[name];
      if (factor) {
        const converted = Number(value) * factor[1][unit?.toLowerCase()];
        if (converted) parsed.spec[factor[0]] = converted;
      }
    }
    const design = {
      ...base,
      designId: thread.id,
      name: thread.name,
      requirements,
      brief,
      architecture: thread.arch,
      ip: thread.ip,
      approved: thread.arch.approved,
      data: null,
      sizes: base.sizes.map((v, i) => parsed.sizes[i] || v),
      spec: base.spec.map((v, i) => parsed.spec[i] || v),
      cc: parsed.cc || base.cc,
      length: parsed.length || 0.5,
    };
    if (isEqualizer(requirements.circuit_type || brief)) {
      design.eq = readEQ(brief.split("\n").reverse().join("\n"));
      if (supply) design.eq.supply = String(supply);
    }
    list.unshift(design);
    localStorage.viraDemo = JSON.stringify(list);
  }
  localStorage.viraCurrent = String(Math.max(0, index));
  location.assign("./#studio");
}
