import { useState } from "react";
import { Modal } from "../../ui";

export function formatEngineeringUnit(raw, baseUnit = "") {
  if (raw == null || raw === "" || raw === "—") return { value: "—", unit: baseUnit };
  const num = typeof raw === "number" ? raw : parseFloat(String(raw).replace(/[^\d.eE+-]/g, ""));
  if (Number.isNaN(num)) return { value: String(raw), unit: baseUnit };

  const prefixes = [
    { factor: 1e9, p: "G" },
    { factor: 1e6, p: "M" },
    { factor: 1e3, p: "k" },
    { factor: 1, p: "" },
    { factor: 1e-3, p: "m" },
    { factor: 1e-6, p: "µ" },
    { factor: 1e-9, p: "n" },
    { factor: 1e-12, p: "p" },
    { factor: 1e-15, p: "f" },
  ];

  if (["Hz", "W", "s", "F", "A", "V"].includes(baseUnit) && num !== 0) {
    const abs = Math.abs(num);
    for (const { factor, p } of prefixes) {
      if (abs >= factor) {
        const scaled = Number((num / factor).toPrecision(4));
        return { value: String(scaled), unit: `${p}${baseUnit}` };
      }
    }
  }
  return { value: String(Number(num.toPrecision(4))), unit: baseUnit };
}

function evaluateCompliance(measuredRaw, targetRaw, op = ">=") {
  if (measuredRaw == null || measuredRaw === "—") return "pending";
  if (targetRaw == null || targetRaw === "" || targetRaw === "Target not set") return "no_target";
  const m = parseFloat(String(measuredRaw).replace(/[^\d.eE+-]/g, ""));
  const t = parseFloat(String(targetRaw).replace(/[^\d.eE+-]/g, ""));
  if (Number.isNaN(m) || Number.isNaN(t)) return "pending";
  if (op === "<=") return m <= t ? "pass" : "fail";
  return m >= t ? "pass" : "fail";
}

export function selectFourMetrics(spec = {}, architecture = {}, simResults = null) {
  const ct = (spec.circuit_type || "").toLowerCase();
  const targets = architecture?.targets || {};
  const params = spec?.parameters || {};
  const measured = simResults?.metrics || {};

  const pick = (key, label, unit, op) => {
    const rawTarget = targets[key] ?? params[key]?.original ?? params[key]?.value ?? spec[key] ?? null;
    const rawMeas = measured[key]?.value ?? measured[key] ?? null;
    const fmtMeas = formatEngineeringUnit(rawMeas, unit);
    const status = evaluateCompliance(rawMeas, rawTarget, op);
    const sym = op === "<=" ? "≤" : "≥";
    let targetText = "Target not set";
    if (rawTarget != null && rawTarget !== "") {
      if (typeof rawTarget === "number") {
        const fmtT = formatEngineeringUnit(rawTarget, unit);
        targetText = `${sym} ${fmtT.value}${fmtT.unit ? " " + fmtT.unit : ""}`;
      } else {
        targetText = `${sym} ${rawTarget}${String(rawTarget).includes(unit) || !unit ? "" : " " + unit}`;
      }
    }

    return {
      key,
      label,
      measuredValue: fmtMeas.value,
      measuredUnit: fmtMeas.value === "—" ? "" : fmtMeas.unit,
      targetText,
      rawTarget: rawTarget ?? "",
      status,
    };
  };

  if (ct.includes("ldo") || ct.includes("low-dropout")) {
    return [
      pick("output_V", "Output voltage", "V", ">="),
      pick("load_A", "Max load current", "A", ">="),
      pick("dropout_V", "Dropout voltage", "V", "<="),
      pick("load_F", "Output capacitor", "F", ">="),
    ];
  }

  if (ct.includes("op") || ct.includes("amp")) {
    return [
      pick("dc_gain", "DC gain", "dB", ">="),
      pick("ugbw", "Unity-gain BW", "Hz", ">="),
      pick("phase_margin", "Phase margin", "°", ">="),
      pick("power", "Power", "W", "<="),
    ];
  }

  if (ct.includes("ring") || ct.includes("osc")) {
    return [
      pick("frequency", "Oscillation freq", "Hz", ">="),
      pick("prop_delay", "Prop. delay", "s", "<="),
      pick("duty_cycle", "Duty cycle", "%", ">="),
      pick("power", "Power", "W", "<="),
    ];
  }

  if (ct.includes("rc") || ct.includes("filter")) {
    return [
      pick("cutoff_freq", "Cutoff freq", "Hz", ">="),
      pick("passband_gain", "Passband gain", "dB", ">="),
      pick("time_constant", "Time constant", "s", "<="),
      pick("attenuation", "Attenuation", "dB", ">="),
    ];
  }

  return [
    pick("dc_gain", "Gain", "dB", ">="),
    pick("bandwidth", "Bandwidth", "Hz", ">="),
    pick("frequency", "Frequency", "Hz", ">="),
    pick("power", "Power", "W", "<="),
  ];
}

export default function DesignTargetsDashboard({
  spec = {},
  architecture = {},
  simResults = null,
  onUpdateTargets,
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState({});
  const metrics = selectFourMetrics(spec, architecture, simResults);

  function openEdit() {
    const init = {};
    metrics.forEach((m) => {
      init[m.key] = m.rawTarget;
    });
    setDraft(init);
    setEditing(true);
  }

  function saveEdit(e) {
    e.preventDefault();
    onUpdateTargets?.(draft);
    setEditing(false);
  }

  return (
    <section className="ds-section" aria-label="Design Targets" style={{ padding: "14px 18px" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
        <h2 className="ds-section-title">Design Targets</h2>
        {onUpdateTargets && (
          <button type="button" className="ds-icon-btn" onClick={openEdit}>
            Edit Targets
          </button>
        )}
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(4, minmax(0, 1fr))",
          gap: 0,
        }}
      >
        {metrics.map((m, idx) => {
          const statusColor =
            m.status === "pass"
              ? "var(--green)"
              : m.status === "fail"
                ? "var(--red)"
                : "var(--sub)";
          const prefix =
            m.status === "pass" ? "✓ " : m.status === "fail" ? "✕ " : "";
          const suffix =
            m.status === "pending" && m.targetText !== "Target not set"
              ? " · Pending"
              : "";

          return (
            <div
              key={m.key}
              style={{
                borderLeft: idx === 0 ? "none" : "1px solid var(--edge)",
                paddingLeft: idx === 0 ? 0 : 16,
                paddingRight: 12,
                display: "flex",
                flexDirection: "column",
                gap: 4,
              }}
            >
              <span style={{ fontSize: 12, color: "var(--sub)" }}>{m.label}</span>
              <div style={{ fontSize: 22, fontWeight: 650, fontFamily: "var(--mono)", lineHeight: 1.25 }}>
                {m.measuredValue}
                {m.measuredUnit && (
                  <span style={{ fontSize: 13, fontWeight: 400, marginLeft: 4, color: "var(--sub)" }}>
                    {m.measuredUnit}
                  </span>
                )}
              </div>
              <span style={{ fontSize: 12, fontFamily: "var(--mono)", color: statusColor }}>
                {prefix}
                {m.targetText}
                {suffix}
              </span>
            </div>
          );
        })}
      </div>

      {editing && (
        <Modal title="Edit Design Targets" close={() => setEditing(false)}>
          <form onSubmit={saveEdit} style={{ display: "grid", gap: 12 }}>
            {metrics.map((m) => (
              <label key={m.key}>
                {m.label}
                <input
                  type="text"
                  value={draft[m.key] ?? ""}
                  placeholder="Enter target threshold"
                  onChange={(e) => setDraft({ ...draft, [m.key]: e.target.value })}
                />
              </label>
            ))}
            <div style={{ display: "flex", gap: 8, justifyContent: "flex-end", marginTop: 6 }}>
              <button type="button" onClick={() => setEditing(false)}>
                Cancel
              </button>
              <button type="submit" className="primary">
                Save Targets
              </button>
            </div>
          </form>
        </Modal>
      )}
    </section>
  );
}
