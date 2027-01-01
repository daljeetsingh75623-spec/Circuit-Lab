import { useState, useRef, useEffect } from "react";
import SchematicToolbar from "./SchematicToolbar";

function fmtDim(d) {
  if (d.width_m != null && d.length_m != null) {
    const w = Number((d.width_m * 1e6).toPrecision(4));
    const l = Number((d.length_m * 1e6).toPrecision(4));
    return `${w}u / ${l}u`;
  }
  return d.value || d.model || "";
}

function isPmos(d) {
  const m = String(d.model || "").toLowerCase();
  return m === "p" || m.includes("pmos") || m.includes("pfet");
}

function isNmos(d) {
  const m = String(d.model || "").toLowerCase();
  return m === "n" || m.includes("nmos") || m.includes("nfet");
}

function MosSymbol({ x, y, pmos, selected, highlighted, onClick, onHover, d }) {
  const stroke = selected ? "#54d9b1" : highlighted ? "#81b6ff" : "#e6edf7";
  const sw = selected || highlighted ? 2.4 : 1.8;
  return (
    <g
      transform={`translate(${x}, ${y})`}
      className="mos"
      onClick={(e) => {
        e.stopPropagation();
        onClick(d.id);
      }}
      onMouseEnter={() => onHover(d)}
      onMouseLeave={() => onHover(null)}
    >
      <rect x="-42" y="-36" width="84" height="72" fill="transparent" />
      <g fill="none" stroke={stroke} strokeWidth={sw} strokeLinecap="round">
        {/* Drain / Source vertical + channel */}
        <path d="M12 -28 V-14 H-4 V14 H12 V28" />
        {/* Gate */}
        <path d="M-11 -14 V14" />
        <path d={pmos ? "M-28 0 H-19" : "M-28 0 H-11"} />
        {pmos && <circle cx="-15" cy="0" r="3.5" fill="var(--bg)" />}
        {/* Bulk */}
        <path d="M-4 0 H24" />
      </g>
      <text x="18" y="-8" fill={stroke} fontSize="12" fontWeight="600" fontFamily="var(--mono)">
        {d.id}
      </text>
      <text x="18" y="10" fill="var(--sub)" fontSize="10" fontFamily="var(--mono)">
        {fmtDim(d)}
      </text>
    </g>
  );
}

function CapSymbol({ x, y, selected, highlighted, onClick, onHover, d }) {
  const stroke = selected ? "#54d9b1" : highlighted ? "#81b6ff" : "#e6edf7";
  const sw = selected || highlighted ? 2.4 : 1.8;
  return (
    <g
      transform={`translate(${x}, ${y})`}
      style={{ cursor: "pointer" }}
      onClick={(e) => {
        e.stopPropagation();
        onClick(d.id);
      }}
      onMouseEnter={() => onHover(d)}
      onMouseLeave={() => onHover(null)}
    >
      <rect x="-24" y="-28" width="60" height="56" fill="transparent" />
      <g fill="none" stroke={stroke} strokeWidth={sw}>
        <path d="M0 -24 V-4 M-14 -4 H14 M-14 4 H14 M0 4 V24" />
      </g>
      <text x="18" y="-4" fill={stroke} fontSize="11" fontWeight="600" fontFamily="var(--mono)">
        {d.id}
      </text>
      <text x="18" y="10" fill="var(--sub)" fontSize="10" fontFamily="var(--mono)">
        {d.value || "C"}
      </text>
    </g>
  );
}

function SourceSymbol({ x, y, selected, highlighted, onClick, onHover, d }) {
  const stroke = selected ? "#54d9b1" : highlighted ? "#81b6ff" : "#e6edf7";
  const sw = selected || highlighted ? 2.4 : 1.8;
  return (
    <g
      transform={`translate(${x}, ${y})`}
      style={{ cursor: "pointer" }}
      onClick={(e) => {
        e.stopPropagation();
        onClick(d.id);
      }}
      onMouseEnter={() => onHover(d)}
      onMouseLeave={() => onHover(null)}
    >
      <circle cx="0" cy="0" r="18" fill="var(--bg)" stroke={stroke} strokeWidth={sw} />
      <path d="M0 -28 V-18 M0 18 V28 M-5 -6 H5 M0 -11 V-1 M-5 8 H5" stroke={stroke} strokeWidth={sw} />
      <text x="24" y="-4" fill={stroke} fontSize="11" fontWeight="600" fontFamily="var(--mono)">
        {d.id}
      </text>
      <text x="24" y="10" fill="var(--sub)" fontSize="10" fontFamily="var(--mono)">
        {d.value || "VDD"}
      </text>
    </g>
  );
}

function ResSymbol({ x, y, selected, highlighted, onClick, onHover, d }) {
  const stroke = selected ? "#54d9b1" : highlighted ? "#81b6ff" : "#e6edf7";
  const sw = selected || highlighted ? 2.4 : 1.8;
  return (
    <g
      transform={`translate(${x}, ${y})`}
      style={{ cursor: "pointer" }}
      onClick={(e) => {
        e.stopPropagation();
        onClick(d.id);
      }}
      onMouseEnter={() => onHover(d)}
      onMouseLeave={() => onHover(null)}
    >
      <rect x="-18" y="-28" width="56" height="56" fill="transparent" />
      <path
        d="M0 -28 V-16 L7 -12 L-7 -6 L7 0 L-7 6 L7 12 L0 16 V28"
        fill="none"
        stroke={stroke}
        strokeWidth={sw}
        strokeLinejoin="round"
      />
      <text x="16" y="-4" fill={stroke} fontSize="11" fontWeight="600" fontFamily="var(--mono)">
        {d.id}
      </text>
      <text x="16" y="10" fill="var(--sub)" fontSize="10" fontFamily="var(--mono)">
        {d.value || "R"}
      </text>
    </g>
  );
}

function CurrentSourceSymbol({ x, y, selected, highlighted, onClick, onHover, d }) {
  const stroke = selected ? "#54d9b1" : highlighted ? "#81b6ff" : "#e6edf7";
  const sw = selected || highlighted ? 2.4 : 1.8;
  return (
    <g
      transform={`translate(${x}, ${y})`}
      style={{ cursor: "pointer" }}
      onClick={(e) => {
        e.stopPropagation();
        onClick(d.id);
      }}
      onMouseEnter={() => onHover(d)}
      onMouseLeave={() => onHover(null)}
    >
      <circle cx="0" cy="0" r="18" fill="var(--bg)" stroke={stroke} strokeWidth={sw} />
      <path d="M0 -28 V-18 M0 18 V28 M0 -10 V10 M-5 4 L0 11 L5 4" fill="none" stroke={stroke} strokeWidth={sw} strokeLinecap="round" strokeLinejoin="round" />
      <text x="24" y="-4" fill={stroke} fontSize="11" fontWeight="600" fontFamily="var(--mono)">
        {d.id}
      </text>
      <text x="24" y="10" fill="var(--sub)" fontSize="10" fontFamily="var(--mono)">
        {d.value || "I"}
      </text>
    </g>
  );
}

export default function SchematicViewer({
  architecture,
  spec,
  selectedDevice,
  selectedNode,
  onSelectDevice,
  onSelectNode,
  svgRef,
  fitTrigger,
}) {
  const devices = architecture?.devices || [];
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const [hovered, setHovered] = useState(null);
  const dragStart = useRef({ x: 0, y: 0 });

  useEffect(() => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  }, [fitTrigger, architecture]);

  if (!devices.length) {
    return (
      <div className="ds-schematic-wrap" style={{ display: "grid", placeItems: "center", padding: 24 }}>
        <div style={{ textAlign: "center", maxWidth: 420 }}>
          <h3>Schematic Unavailable</h3>
          <p className="muted" style={{ marginTop: 8 }}>
            No device connectivity data is available for this circuit architecture.
          </p>
        </div>
      </div>
    );
  }

  const pmosList = devices.filter(isPmos);
  const nmosList = devices.filter(isNmos);
  const capList = devices.filter((d) => d.id.startsWith("C"));
  const vSources = devices.filter((d) => d.id.startsWith("V"));

  const isLdo =
    devices.some((d) => d.id === "Mp") &&
    devices.some((d) => d.id === "Rfb1");

  const isRingOsc =
    !isLdo &&
    ((spec?.circuit_type || "").toLowerCase().includes("ring") ||
      (pmosList.length >= 3 && pmosList.length === nmosList.length));

  const stages = isRingOsc ? pmosList.length : 0;
  const vbWidth = isLdo ? 1040 : isRingOsc ? Math.max(920, 220 + stages * 170) : Math.max(820, devices.length * 160);
  const vbHeight = isLdo ? 560 : 420;

  function handleWheel(e) {
    e.preventDefault();
    const delta = e.deltaY < 0 ? 0.1 : -0.1;
    setZoom((z) => Math.min(2.5, Math.max(0.4, Number((z + delta).toFixed(2)))));
  }

  function handleMouseDown(e) {
    setDragging(true);
    dragStart.current = { x: e.clientX - pan.x, y: e.clientY - pan.y };
  }

  function handleMouseMove(e) {
    if (!dragging) return;
    setPan({ x: e.clientX - dragStart.current.x, y: e.clientY - dragStart.current.y });
  }

  function handleMouseUp() {
    setDragging(false);
  }

  const deviceMatchesNode = (d) =>
    selectedNode && Object.values(d.pins || {}).includes(selectedNode);

  return (
    <div
      className="ds-schematic-wrap"
      onWheel={handleWheel}
      onMouseDown={handleMouseDown}
      onMouseMove={handleMouseMove}
      onMouseUp={handleMouseUp}
      onMouseLeave={handleMouseUp}
      onClick={() => {
        onSelectDevice?.(null);
        onSelectNode?.(null);
      }}
    >
      <svg
        ref={svgRef}
        className="ds-schematic-svg"
        viewBox={`0 0 ${vbWidth} ${vbHeight}`}
        xmlns="http://www.w3.org/2000/svg"
      >
        <g transform={`translate(${pan.x}, ${pan.y}) scale(${zoom})`} style={{ transformOrigin: "center" }}>
          {isLdo ? (
            (() => {
              const byId = Object.fromEntries(devices.map((d) => [d.id, d]));
              const wire = "var(--wire)";
              const dot = (cx, cy) => <circle cx={cx} cy={cy} r="3.5" fill={wire} />;
              const netLabel = (x, y, label, nodeKey) => (
                <text
                  x={x}
                  y={y}
                  fill={selectedNode === nodeKey ? "#54d9b1" : "#f0f4fa"}
                  fontSize="12"
                  fontWeight="700"
                  fontFamily="var(--mono)"
                  style={{ cursor: "pointer" }}
                  onClick={(e) => {
                    e.stopPropagation();
                    onSelectNode?.(nodeKey);
                  }}
                >
                  {label}
                </text>
              );
              const sym = (Comp, id, x, y, extra = {}) =>
                byId[id] ? (
                  <Comp
                    x={x}
                    y={y}
                    d={byId[id]}
                    selected={selectedDevice === id}
                    highlighted={deviceMatchesNode(byId[id])}
                    onClick={onSelectDevice}
                    onHover={setHovered}
                    {...extra}
                  />
                ) : null;
              return (
                <>
                  {/* VIN top rail & GND bottom rail */}
                  <path d="M 80 60 H 592" stroke={wire} strokeWidth="2.5" />
                  <path d="M 80 500 H 940" stroke={wire} strokeWidth="2.5" />
                  {netLabel(86, 48, "VIN", "vdd")}
                  {netLabel(86, 522, "GND", "0")}

                  {/* Vdd source */}
                  <path d="M 80 60 V 252 M 80 308 V 500" stroke={wire} strokeWidth="2" />
                  {sym(SourceSymbol, "Vdd", 80, 280)}

                  {/* Iref & M6 bias */}
                  <path d="M 210 60 V 152 M 210 208 V 352 M 210 408 V 500" stroke={wire} strokeWidth="2" />
                  {dot(210, 60)}
                  {dot(210, 500)}
                  {sym(CurrentSourceSymbol, "Iref", 210, 180)}
                  {sym(MosSymbol, "M6", 198, 380, { pmos: false })}

                  {/* Vref */}
                  <path d="M 140 260 H 252 M 140 260 V 352 M 140 408 V 500" stroke={wire} strokeWidth="2" />
                  {dot(140, 500)}
                  {netLabel(146, 250, "VREF", "vref")}
                  {sym(SourceSymbol, "Vref", 140, 380)}

                  {/* Error amp PMOS load M3, M4 */}
                  <path d="M 292 60 V 112 M 412 60 V 112" stroke={wire} strokeWidth="2" />
                  {dot(292, 60)}
                  {dot(412, 60)}
                  {sym(MosSymbol, "M3", 280, 140, { pmos: true })}
                  {sym(MosSymbol, "M4", 400, 140, { pmos: true })}
                  {/* M3-M4 gate tie */}
                  <path d="M 252 140 H 372 M 292 168 V 200 H 252 V 140" stroke={wire} strokeWidth="1.8" fill="none" />
                  {dot(292, 200)}

                  {/* Error amp NMOS pair M1, M2 */}
                  <path d="M 292 168 V 232 M 412 168 V 232" stroke={wire} strokeWidth="2" />
                  {sym(MosSymbol, "M1", 280, 260, { pmos: false })}
                  {sym(MosSymbol, "M2", 400, 260, { pmos: false })}

                  {/* Tail M5 */}
                  <path d="M 292 288 V 320 H 412 V 288 M 352 320 V 352 M 352 408 V 500" stroke={wire} strokeWidth="2" fill="none" />
                  {dot(352, 320)}
                  {dot(352, 500)}
                  {sym(MosSymbol, "M5", 340, 380, { pmos: false })}
                  {/* M6-M5 bias gate tie */}
                  <path d="M 210 335 H 312 V 380" stroke={wire} strokeWidth="1.8" fill="none" />
                  {dot(210, 335)}

                  {/* Mp pass device */}
                  <path d="M 592 60 V 132" stroke={wire} strokeWidth="2" />
                  {dot(592, 60)}
                  {/* ea_out to Mp gate */}
                  <path d="M 412 200 H 500 V 160 H 552" stroke={wire} strokeWidth="2" fill="none" />
                  {dot(412, 200)}
                  {sym(MosSymbol, "Mp", 580, 160, { pmos: true })}

                  {/* VOUT rail */}
                  <path d="M 592 188 V 220 H 940" stroke={wire} strokeWidth="2.5" fill="none" />
                  {netLabel(610, 210, "VOUT", "out")}

                  {/* Feedback divider Rfb1, Rfb2 */}
                  <path d="M 720 220 V 262 M 720 318 V 392 M 720 448 V 500" stroke={wire} strokeWidth="2" />
                  {dot(720, 220)}
                  {dot(720, 355)}
                  {dot(720, 500)}
                  {sym(ResSymbol, "Rfb1", 720, 290)}
                  {sym(ResSymbol, "Rfb2", 720, 420)}
                  {netLabel(732, 350, "FB", "fb")}

                  {/* FB wire back to M2 gate */}
                  <path d="M 720 355 H 460 V 300 H 372 V 260" stroke={wire} strokeWidth="1.8" fill="none" />

                  {/* Cout */}
                  <path d="M 830 220 V 336 M 830 384 V 500" stroke={wire} strokeWidth="2" />
                  {dot(830, 220)}
                  {dot(830, 500)}
                  {sym(CapSymbol, "Cout", 830, 360)}

                  {/* Rload */}
                  <path d="M 940 220 V 332 M 940 388 V 500" stroke={wire} strokeWidth="2" />
                  {dot(940, 220)}
                  {dot(940, 500)}
                  {sym(ResSymbol, "Rload", 940, 360)}
                </>
              );
            })()
          ) : isRingOsc ? (
            <>
              {/* VDD & GND Rails */}
              <path
                d={`M 70 50 H ${vbWidth - 60}`}
                stroke={selectedNode === "VDD" ? "#54d9b1" : "var(--wire)"}
                strokeWidth="2.4"
              />
              <text x="40" y="54" fill="var(--v)" fontSize="13" fontWeight="600" fontFamily="var(--mono)">
                VDD
              </text>

              <path
                d={`M 70 360 H ${vbWidth - 60}`}
                stroke={selectedNode === "0" || selectedNode === "GND" ? "#54d9b1" : "var(--wire)"}
                strokeWidth="2.4"
              />
              <text x="40" y="364" fill="var(--v)" fontSize="13" fontWeight="600" fontFamily="var(--mono)">
                GND
              </text>

              {/* Supply Source */}
              {vSources[0] && (
                <>
                  <path d="M 100 50 V 177 M 100 233 V 360" stroke="var(--wire)" strokeWidth="2" />
                  <circle cx="100" cy="50" r="3.5" fill="var(--wire)" />
                  <circle cx="100" cy="360" r="3.5" fill="var(--wire)" />
                  <SourceSymbol
                    x={100}
                    y={205}
                    d={vSources[0]}
                    selected={selectedDevice === vSources[0].id}
                    highlighted={deviceMatchesNode(vSources[0])}
                    onClick={onSelectDevice}
                    onHover={setHovered}
                  />
                </>
              )}

              {/* Stages */}
              {pmosList.map((pm, idx) => {
                const nm = nmosList[idx];
                const cap = capList[idx];
                const sx = 230 + idx * 165;
                const outNode = Object.values(pm.pins || {})[0] || `n${idx + 1}`;
                const nextX = 230 + (idx + 1) * 165;

                return (
                  <g key={pm.id}>
                    {/* PMOS to VDD */}
                    <path d={`M ${sx + 12} 50 V 102`} stroke="var(--wire)" strokeWidth="2" />
                    <circle cx={sx + 12} cy="50" r="3.5" fill="var(--wire)" />

                    {/* PMOS to NMOS Drain */}
                    <path d={`M ${sx + 12} 158 V 252`} stroke="var(--wire)" strokeWidth="2" />

                    {/* NMOS to GND */}
                    <path d={`M ${sx + 12} 308 V 360`} stroke="var(--wire)" strokeWidth="2" />
                    <circle cx={sx + 12} cy="360" r="3.5" fill="var(--wire)" />

                    {/* Shared Gate */}
                    <path d={`M ${sx - 28} 130 V 280`} stroke="var(--wire)" strokeWidth="2" />
                    <path d={`M ${sx - 45} 205 H ${sx - 28}`} stroke="var(--wire)" strokeWidth="2" />
                    <circle cx={sx - 28} cy="205" r="3.5" fill="var(--wire)" />

                    {/* Output node & connection to next stage */}
                    <circle cx={sx + 12} cy="205" r="4" fill="var(--wire)" />
                    <text
                      x={sx + 20}
                      y="198"
                      fill={selectedNode === outNode ? "#54d9b1" : "#f0f4fa"}
                      fontSize="12"
                      fontWeight="600"
                      fontFamily="var(--mono)"
                      style={{ cursor: "pointer" }}
                      onClick={(e) => {
                        e.stopPropagation();
                        onSelectNode?.(outNode);
                      }}
                    >
                      {outNode}
                    </text>

                    {idx < stages - 1 && (
                      <path d={`M ${sx + 12} 205 H ${nextX - 45}`} stroke="var(--wire)" strokeWidth="2" />
                    )}

                    {/* Load Capacitor */}
                    {cap && (
                      <>
                        <path d={`M ${sx + 60} 205 V 265 M ${sx + 60} 313 V 360`} stroke="var(--wire)" strokeWidth="2" />
                        <path d={`M ${sx + 12} 205 H ${sx + 60}`} stroke="var(--wire)" strokeWidth="2" />
                        <circle cx={sx + 60} cy="205" r="3.5" fill="var(--wire)" />
                        <circle cx={sx + 60} cy="360" r="3.5" fill="var(--wire)" />
                        <CapSymbol
                          x={sx + 60}
                          y={289}
                          d={cap}
                          selected={selectedDevice === cap.id}
                          highlighted={deviceMatchesNode(cap)}
                          onClick={onSelectDevice}
                          onHover={setHovered}
                        />
                      </>
                    )}

                    <MosSymbol
                      x={sx}
                      y={130}
                      pmos
                      d={pm}
                      selected={selectedDevice === pm.id}
                      highlighted={deviceMatchesNode(pm)}
                      onClick={onSelectDevice}
                      onHover={setHovered}
                    />
                    {nm && (
                      <MosSymbol
                        x={sx}
                        y={280}
                        pmos={false}
                        d={nm}
                        selected={selectedDevice === nm.id}
                        highlighted={deviceMatchesNode(nm)}
                        onClick={onSelectDevice}
                        onHover={setHovered}
                      />
                    )}
                  </g>
                );
              })}

              {/* Feedback Wire from Last Stage Output back to Stage 1 Input */}
              {stages > 0 && (
                <path
                  d={`M ${230 + (stages - 1) * 165 + 12} 205 H ${vbWidth - 40} V 390 H 165 V 205 H 185`}
                  fill="none"
                  stroke="var(--wire)"
                  strokeWidth="2"
                  strokeDasharray="6 3"
                />
              )}
            </>
          ) : (
            /* Generic Topology-Driven Layout */
            <>
              <path d={`M 50 50 H ${vbWidth - 50}`} stroke="var(--wire)" strokeWidth="2.2" />
              <text x="20" y="54" fill="var(--v)" fontSize="12" fontFamily="var(--mono)">VDD</text>
              <path d={`M 50 360 H ${vbWidth - 50}`} stroke="var(--wire)" strokeWidth="2.2" />
              <text x="20" y="364" fill="var(--v)" fontSize="12" fontFamily="var(--mono)">GND</text>
              {devices.map((d, i) => {
                const dx = 130 + i * 140;
                const dy = 205;
                if (isPmos(d) || isNmos(d)) {
                  return (
                    <MosSymbol
                      key={d.id}
                      x={dx}
                      y={dy}
                      pmos={isPmos(d)}
                      d={d}
                      selected={selectedDevice === d.id}
                      highlighted={deviceMatchesNode(d)}
                      onClick={onSelectDevice}
                      onHover={setHovered}
                    />
                  );
                }
                if (d.id.startsWith("C")) {
                  return (
                    <CapSymbol
                      key={d.id}
                      x={dx}
                      y={dy}
                      d={d}
                      selected={selectedDevice === d.id}
                      highlighted={deviceMatchesNode(d)}
                      onClick={onSelectDevice}
                      onHover={setHovered}
                    />
                  );
                }
                return (
                  <SourceSymbol
                    key={d.id}
                    x={dx}
                    y={dy}
                    d={d}
                    selected={selectedDevice === d.id}
                    highlighted={deviceMatchesNode(d)}
                    onClick={onSelectDevice}
                    onHover={setHovered}
                  />
                );
              })}
            </>
          )}
        </g>
      </svg>

      {hovered && (
        <div className="ds-tooltip">
          <strong>{hovered.id}</strong> ({hovered.model || "Device"}) · {fmtDim(hovered)}
          <div style={{ color: "var(--sub)", marginTop: 2 }}>
            {Object.entries(hovered.pins || {})
              .map(([k, v]) => `${k}:${v}`)
              .join("  ")}
          </div>
        </div>
      )}

      <SchematicToolbar
        zoom={zoom}
        onZoomIn={() => setZoom((z) => Math.min(2.5, Number((z + 0.15).toFixed(2))))}
        onZoomOut={() => setZoom((z) => Math.max(0.4, Number((z - 0.15).toFixed(2))))}
        onReset={() => {
          setZoom(1);
          setPan({ x: 0, y: 0 });
        }}
        onFit={() => {
          setZoom(1);
          setPan({ x: 0, y: 0 });
        }}
      />
    </div>
  );
}
