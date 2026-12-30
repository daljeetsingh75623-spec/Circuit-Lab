import catalog from "../../backend/app/data/reference_ic_kb.json";
import sky130 from "../../backend/app/data/sky130_rules.json";
import { projects } from "./design";

export { sky130 };

const families = [
  [/\b(?:op[- \u2010-\u2015]?amp|operational amplifier)\b/i, "Op-Amp"],
  [/\b(?:ctle|continuous[- ]time linear equalizer)\b/i, "Differential CTLE"],
  [/\b(?:strongarm|comparator)\b/i, "Comparator"],
  [/\bring[- ]oscillator\b/i, "Ring Oscillator"],
  [/\bcurrent[- ]mirror\b/i, "Current Mirror"],
];

export function referenceById(id) {
  return catalog.find((c) => c.design_id === id);
}

function mentioned(text) {
  return new Set(text.toUpperCase().match(/\bIC\d+\b/g) || []);
}

export function circuitFamily(text) {
  const ids = mentioned(text);
  return (
    catalog.find((c) => ids.has(c.design_id))?.circuit_type ||
    families.find(([pattern]) => pattern.test(text))?.[1] ||
    null
  );
}

export function localMatches(thread) {
  const req = thread.req;
  const prompt = req.raw_prompt || "";
  const ids = mentioned(prompt);
  const family =
    circuitFamily(req.circuit_type || "") ||
    req.circuit_type ||
    circuitFamily(prompt);
  const useSky130 = req.pdk_name
    ? /^sky130a?$/i.test(req.pdk_name)
    : /\bsky130a?\b/i.test(prompt);
  const matches = [];
  for (const ref of catalog) {
    const explicit = ids.has(ref.design_id);
    if (
      !explicit &&
      family !== ref.circuit_type &&
      !/^sky130a?$/i.test(prompt.trim())
    )
      continue;
    const candidate = useSky130 && sky130.circuits[ref.design_id];
    matches.push({
      design_id: ref.design_id,
      design_name: ref.design_name,
      circuit_type: ref.circuit_type,
      supply_voltage: ref.supply_voltage,
      pdk_name: candidate ? sky130.profile.process : ref.pdk_name,
      similarity_score: explicit ? 1 : family ? 0.65 : 0.25,
      reusable_blocks: ref.reusable_blocks,
      required_modifications: [
        candidate ? candidate.design_rules : ref.design_rules,
      ],
      compatibility_gaps: [
        candidate ? "SKY130A simulation pending." : ref.checks_still_required,
      ],
    });
  }
  for (const design of projects()) {
    const saved = design.requirements;
    if (!family || !saved || design.designId === thread.id || !design.designId)
      continue;
    if (
      (circuitFamily(saved.circuit_type || "") || saved.circuit_type) !== family
    )
      continue;
    const sameSupply =
      req.supply_voltage && req.supply_voltage === saved.supply_voltage;
    const sameProcess = req.pdk_name && req.pdk_name === saved.pdk_name;
    matches.push({
      design_id: design.designId,
      design_name: design.name,
      circuit_type: saved.circuit_type,
      supply_voltage: saved.supply_voltage,
      pdk_name: saved.pdk_name,
      similarity_score:
        0.5 + (sameSupply ? 0.15 : 0) + (sameProcess ? 0.25 : 0),
      reusable_blocks: design.architecture?.blocks?.map((b) => b.name) || [],
      required_modifications: [],
      compatibility_gaps: ["Review the saved design before reuse."],
    });
  }
  matches.sort((a, b) => b.similarity_score - a.similarity_score);
  return { matches };
}
