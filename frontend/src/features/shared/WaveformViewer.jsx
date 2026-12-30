import { useState, useRef } from "react";

const COLORS = ["#589eff", "#54d9b1", "#ff9a86", "#c792ea", "#ffd580"];

export default function WaveformViewer({
  waveforms = [],
  xLabel = "Time / Frequency",
  yLabel = "Amplitude",
  title = "Simulation Waveforms",
}) {
  const [hidden, setHidden] = useState({});
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [fullscreen, setFullscreen] = useState(false);
  const [hoverIdx, setHoverIdx] = useState(null);
  const svgRef = useRef(null);

  if (!waveforms.length) {
    return (
      <div className="ds-section" style={{ padding: 28, textAlign: "center" }}>
        <h3>No Simulation Waveforms Available</h3>
        <p className="muted" style={{ marginTop: 6 }}>
          Click <strong>Run Simulation</strong> to execute ngspice and plot real waveform data for this revision.
        </p>
      </div>
    );
  }

  const visible = waveforms.filter((w) => !hidden[w.name]);
  const allPts = visible.flatMap((w) => w.points || []);
  const xs = allPts.map((p) => p.x);
  const ys = allPts.map((p) => p.y);
  const minX = xs.length ? Math.min(...xs) : 0;
  const maxX = xs.length ? Math.max(...xs) : 1;
  const minY = ys.length ? Math.min(...ys) : 0;
  const maxY = ys.length ? Math.max(...ys) : 1;
  const dx = maxX - minX || 1;
  const dy = maxY - minY || 1;

  const W = 760;
  const H = 300;
  const padL = 56;
  const padR = 20;
  const padT = 20;
  const padB = 36;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const toSvgX = (x) => padL + ((x - minX) / dx) * plotW;
  const toSvgY = (y) => padT + plotH - ((y - minY) / dy) * plotH;

  function downloadCsv() {
    const headers = ["x", ...visible.map((w) => w.name)].join(",");
    const len = Math.max(0, ...visible.map((w) => w.points?.length || 0));
    const lines = [];
    for (let i = 0; i < len; i++) {
      const xVal = visible[0]?.points?.[i]?.x ?? i;
      const vals = visible.map((w) => w.points?.[i]?.y ?? "");
      lines.push([xVal, ...vals].join(","));
    }
    const blob = new Blob([headers + "\n" + lines.join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "simulation-waveforms.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  function downloadSvg() {
    if (!svgRef.current) return;
    const str = new XMLSerializer().serializeToString(svgRef.current);
    const blob = new Blob([str], { type: "image/svg+xml" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "simulation-waveform.svg";
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <section className={`ds-section ${fullscreen ? "ds-fullscreen" : ""}`} aria-label={title}>
      <div className="ds-section-head">
        <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <h2 className="ds-section-title">{title}</h2>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {waveforms.map((w, i) => (
              <button
                key={w.name}
                type="button"
                className="ds-chip"
                style={{
                  opacity: hidden[w.name] ? 0.45 : 1,
                  borderColor: COLORS[i % COLORS.length],
                }}
                onClick={() => setHidden((h) => ({ ...h, [w.name]: !h[w.name] }))}
              >
                {w.name}
              </button>
            ))}
          </div>
        </div>
        <div style={{ display: "flex", gap: 6 }}>
          <button type="button" className="ds-icon-btn" onClick={() => setZoom((z) => Math.min(3, z + 0.2))}>+</button>
          <button type="button" className="ds-icon-btn" onClick={() => setZoom((z) => Math.max(0.5, z - 0.2))}>−</button>
          <button type="button" className="ds-icon-btn" onClick={() => { setZoom(1); setPan({ x: 0, y: 0 }); }}>Reset</button>
          <button type="button" className="ds-icon-btn" onClick={downloadCsv}>CSV</button>
          <button type="button" className="ds-icon-btn" onClick={downloadSvg}>SVG</button>
          <button type="button" className="ds-icon-btn" onClick={() => setFullscreen((f) => !f)}>
            {fullscreen ? "Exit" : "Fullscreen"}
          </button>
        </div>
      </div>

      <div style={{ background: "var(--bg)", padding: 12, overflow: "hidden" }}>
        <svg
          ref={svgRef}
          viewBox={`0 0 ${W} ${H}`}
          style={{ width: "100%", height: fullscreen ? "calc(100vh - 140px)" : 300, display: "block" }}
          onMouseLeave={() => setHoverIdx(null)}
        >
          <g transform={`translate(${pan.x}, ${pan.y}) scale(${zoom})`}>
            {[0, 0.25, 0.5, 0.75, 1].map((t) => {
              const y = padT + t * plotH;
              const val = (maxY - t * dy).toPrecision(3);
              return (
                <g key={t}>
                  <line x1={padL} y1={y} x2={W - padR} y2={y} stroke="#263142" strokeDasharray="3 3" />
                  <text x={padL - 8} y={y + 4} textAnchor="end" fill="var(--sub)" fontSize="11" fontFamily="var(--mono)">
                    {val}
                  </text>
                </g>
              );
            })}

            {visible.map((w, idx) => {
              const pts = (w.points || [])
                .map((p) => `${toSvgX(p.x).toFixed(1)},${toSvgY(p.y).toFixed(1)}`)
                .join(" ");
              return (
                <polyline
                  key={w.name}
                  points={pts}
                  fill="none"
                  stroke={COLORS[idx % COLORS.length]}
                  strokeWidth="2"
                />
              );
            })}

            <text x={padL + plotW / 2} y={H - 8} textAnchor="middle" fill="var(--sub)" fontSize="11" fontFamily="var(--mono)">
              {xLabel}
            </text>
            <text
              x={14}
              y={padT + plotH / 2}
              textAnchor="middle"
              fill="var(--sub)"
              fontSize="11"
              fontFamily="var(--mono)"
              transform={`rotate(-90 14 ${padT + plotH / 2})`}
            >
              {yLabel}
            </text>
          </g>
        </svg>
      </div>
    </section>
  );
}
