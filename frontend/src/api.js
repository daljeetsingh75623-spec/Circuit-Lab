export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api";

export async function request(path, options = {}) {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    signal: AbortSignal.timeout(90000),
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    const detail = Array.isArray(err.detail) ? err.detail.map(e=>e.loc.slice(1).join(".")+" "+e.msg).join(", ") : err.detail;
    throw new Error(detail || `Request failed (${res.status})`);
  }
  return res.json();
}

export async function ensureBackendDesign(name = "Circuit Lab Project", circuitType = "analog") {
  const existingId = sessionStorage.circuitLabDesignId;
  if (existingId) {
    try {
      const d = await request(`/designs/${existingId}`);
      return d.id;
    } catch {
      sessionStorage.removeItem("circuitLabDesignId");
    }
  }
  const project = await request("/projects", {
    method: "POST",
    body: JSON.stringify({ name }),
  });
  const design = await request(`/projects/${project.id}/designs`, {
    method: "POST",
    body: JSON.stringify({ design_name: name, circuit_type: circuitType }),
  });
  sessionStorage.circuitLabDesignId = design.id;
  return design.id;
}

export function analyzeRequirements(designId, prompt) {
  return request(`/designs/${designId}/requirements/analyze`, {
    method: "POST",
    body: JSON.stringify({ prompt }),
  });
}

export function getRequirements(designId) {
  return request(`/designs/${designId}/requirements`);
}

export function updateRequirements(designId, updates) {
  return request(`/designs/${designId}/requirements`, {
    method: "PUT",
    body: JSON.stringify(updates),
  });
}

export function approveRequirements(designId) {
  return request(`/designs/${designId}/requirements/approve`, {
    method: "POST",
  });
}

export function generateArchitecture(designId, payload = { use_llm: true }) {
  return request(`/designs/${designId}/architecture/generate`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getArchitecture(designId) {
  return request(`/designs/${designId}/architecture`);
}

export function updateArchitecture(designId, updates) {
  return request(`/designs/${designId}/architecture`, {
    method: "PUT",
    body: JSON.stringify(updates),
  });
}

export function approveArchitecture(designId) {
  return request(`/designs/${designId}/architecture/approve`, {
    method: "POST",
  });
}

export function generateSchematic(designId, payload = { use_llm: true }) {
  return request(`/designs/${designId}/schematic/generate`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getSchematic(designId) {
  return request(`/designs/${designId}/schematic`);
}

export function updateSchematic(designId, updates) {
  return request(`/designs/${designId}/schematic`, {
    method: "PUT",
    body: JSON.stringify(updates),
  });
}

export function validateSchematic(designId) {
  return request(`/designs/${designId}/schematic/validate`, {
    method: "POST",
  });
}

export function approveSchematic(designId) {
  return request(`/designs/${designId}/schematic/approve`, {
    method: "POST",
  });
}

export function getNetlist(designId) {
  return request(`/designs/${designId}/schematic/netlist`);
}

export function generateSizing(designId, payload = { use_llm: true }) {
  return request(`/designs/${designId}/sizing/generate`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getSizing(designId) {
  return request(`/designs/${designId}/sizing`);
}

export function updateSizing(designId, componentSizings) {
  return request(`/designs/${designId}/sizing`, {
    method: "PUT",
    body: JSON.stringify({ component_sizings: componentSizings }),
  });
}

export function optimizeSizing(designId, payload) {
  return request(`/designs/${designId}/sizing/optimize`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function applySizing(designId) {
  return request(`/designs/${designId}/sizing/apply`, {
    method: "POST",
  });
}

export function rejectSizing(designId) {
  return request(`/designs/${designId}/sizing/reject`, {
    method: "POST",
  });
}

export function getSizingHistory(designId) {
  return request(`/designs/${designId}/sizing/history`);
}

export function runSimulation(designId, payload = { analyses: ["ac", "transient"] }) {
  return request(`/designs/${designId}/simulation/run`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getSimulation(designId) {
  return request(`/designs/${designId}/simulation`);
}

export function runVerification(designId, payload = { corners: ["tt", "ss", "ff"], check_drc_lvs: true }) {
  return request(`/designs/${designId}/verification/run`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getVerification(designId) {
  return request(`/designs/${designId}/verification`);
}

export function getWorkflow(designId) {
  return request(`/designs/${designId}/workflow`);
}

export function startWorkflow(designId, prompt) {
  return request(`/designs/${designId}/workflow/start`, {
    method: "POST",
    body: JSON.stringify({ prompt, use_llm: true }),
  });
}

export function resumeWorkflow(designId) {
  return request(`/designs/${designId}/workflow/resume`, {
    method: "POST",
  });
}

export function approveWorkflowStage(designId, stage) {
  return request(`/designs/${designId}/workflow/approve`, {
    method: "POST",
    body: JSON.stringify({ stage }),
  });
}

export function rejectWorkflowStage(designId, stage, notes = "") {
  return request(`/designs/${designId}/workflow/reject`, {
    method: "POST",
    body: JSON.stringify({ stage, notes }),
  });
}

export function retryWorkflow(designId, stage = null) {
  return request(`/designs/${designId}/workflow/retry`, {
    method: "POST",
    body: JSON.stringify({ stage }),
  });
}

export function getWorkflowHistory(designId) {
  return request(`/designs/${designId}/workflow/history`);
}

export function getArtifacts(designId) {
  return request(`/designs/${designId}/artifacts`);
}

export function getEngineeringReport(designId) {
  return request(`/designs/${designId}/report`);
}

export function sendChatMessage(message, designId = null) {
  return request("/chat", {
    method: "POST",
    body: JSON.stringify({ message, design_id: designId, use_llm: true }),
  });
}

export function getKnowledgeBaseAsset(designId) {
  return request(`/knowledge-base/assets/${designId}`);
}

export function listProjects() {
  return request("/projects");
}

export function createProject(name, pdkName = null) {
  return request("/projects", {
    method: "POST",
    body: JSON.stringify({ name, pdk_name: pdkName }),
  });
}

export function listProjectDesigns(projectId) {
  return request(`/projects/${projectId}/designs`);
}

export function createDesign(projectId, designName, circuitType = "analog") {
  return request(`/projects/${projectId}/designs`, {
    method: "POST",
    body: JSON.stringify({ design_name: designName, circuit_type: circuitType }),
  });
}

export function searchKnowledgeBase(query) {
  return request(`/knowledge-base/search?q=${encodeURIComponent(query || "")}`);
}

export function reviewDesign(id) {
  return request(`/designs/${id}/chat-review`);
}

export function checkPdk(id, limits) {
  return request(`/designs/${id}/chat-pdk`, {
    method: "POST",
    body: JSON.stringify(limits),
  });
}
