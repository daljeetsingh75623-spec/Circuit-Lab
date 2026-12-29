import { useState } from "react";
import { Button } from "./ui";
import { net, download, keys, labels, units } from "./design";
function Schematic({ p, show, zoom }) {
  return (
    <svg
      style={zoom ? { width: zoom + "%", height: zoom + "%" } : undefined}
      viewBox="0 0 760 365"
      xmlns="http://www.w3.org/2000/svg"
      fontFamily="Consolas,monospace"
      fontSize="15"
      fontWeight="600"
      fill="currentColor"
    >
      <g
        fill="none"
        stroke="var(--wire)"
        strokeWidth="2.3"
        strokeLinejoin="round"
      >
        <path d="M170 36H548M170 36V188M350 36V188M548 36V324M170 240V254H350V240M260 254V324M228 324H580M260 324v14m-13 0h26m-21 6h16m-11 6h6M170 133H232V88H310M232 88H210M350 149H508M350 149V194H441m12 0h95M548 183H675M628 183V224m0 12v88h-48M68 214H130M390 214H443M125 289H220M158 289V318H486V289H508" />
        <path
          stroke="currentColor"
          strokeWidth="3"
          d="M441 179v30m12-30v30M612 224h32m-32 12h32"
        />
      </g>
      {[
        [170, 133],
        [232, 88],
        [350, 149],
        [548, 183],
        [548, 194],
        [628, 183],
        [158, 289],
        [260, 254],
        [350, 36],
        [260, 324],
      ].map(([x, y]) => (
        <circle key={x + "-" + y} cx={x} cy={y} r="4.3" fill="var(--wire)" />
      ))}
      {[
        [176, 24, "VDD · " + p.spec[0] + " V"],
        [21, 219, "VIN+"],
        [405, 233, "VIN−"],
        [685, 188, "VOUT"],
        [63, 294, "VBIAS"],
        [395, 172, "Cc " + p.cc + " pF"],
        [653, 234, "CL"],
        [653, 253, p.spec[1] + " pF"],
      ].map(([x, y, t]) => (
        <text key={x + "-" + y} x={x} y={y} fill="var(--v)">
          {t}
        </text>
      ))}
      {[
        [170, 214, 1],
        [350, 214, -1],
        [170, 88, -1],
        [350, 88, 1],
        [260, 289, 1],
        [548, 149, 1],
        [548, 289, 1],
      ].map(([x, y, d], j) => {
        const pm = [2, 3, 5].includes(j);
        return (
          <g
            key={j}
            className="mos"
            tabIndex={show ? 0 : undefined}
            role={show ? "button" : undefined}
            aria-label={"Edit M" + (j + 1)}
            onClick={() => show(j)}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                show(j);
              }
            }}
            transform={"translate(" + x + " " + y + ")"}
          >
            <title>{`Edit M${j + 1} • W = ${p.sizes[j]} µm`}</title>
            <g transform={"scale(" + d + " 1)"}>
              <rect x="-41" y="-26" width="47" height="52" fill="var(--bg)" />
              <path
                d={"M0-26v9h-18v34H0v9M-25-19v38M-40 0h" + (pm ? 7 : 15)}
                fill="none"
                stroke="currentColor"
                strokeWidth="2.6"
              />
              {pm && (
                <circle
                  cx="-29"
                  r="4"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                />
              )}
            </g>
            <text x={12 * d} y="5" textAnchor={d === 1 ? "start" : "end"}>
              M{j + 1}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
export async function exportDesign(p, ext) {
  const name = "Circuit-Lab-R" + p.rev + "." + ext;
  if (ext === "cir") return download(name, net(p), "text/plain");
  if (ext === "svg") {
    const { renderToStaticMarkup } = await import("react-dom/server");
    return download(
      name,
      renderToStaticMarkup(<Schematic p={p} />)
        .replaceAll("var(--wire)", "#2461bb")
        .replaceAll("var(--v)", "#184f9e")
        .replaceAll("var(--bg)", "white"),
      "image/svg+xml",
    );
  }
  download(name, {
    note: "Demo values only. No SPICE or PDK verification.",
    process: "180 nm CMOS",
    keys,
    labels,
    units,
    ...p,
    chat: undefined,
  });
}
export default function Board({ p, show }) {
  const [tab, setTab] = useState(0),
    [big, expand] = useState(false),
    [zoom, scale] = useState(100);
  return (
    <div className={big ? "card big" : "card"} id="board">
      <div className="row">
        <div className="in tabs">
          {["Schematic", "Netlist"].map((l, j) => (
            <Button
              key={l}
              icon={j ? "code" : "schem"}
              onClick={() => setTab(j)}
              className={tab === j ? "on" : ""}
            >
              {l}
            </Button>
          ))}
        </div>
        <div className="flex">
          <Button
            icon="download"
            label="Download view"
            onClick={() => exportDesign(p, tab ? "cir" : "svg")}
          />
          <Button
            icon="expand"
            label="Toggle full screen"
            onClick={() => expand(!big)}
          />
        </div>
      </div>
      <div className="canvas in">
        <div className="view" id="view">
          {tab ? <pre>{net(p)}</pre> : <Schematic {...{ p, show, zoom }} />}
        </div>
        {!tab && (
          <div className="zoom flex">
            {[-25, 0, 25].map((n) => (
              <button
                key={n}
                className="plain"
                onClick={() =>
                  scale(n ? Math.max(75, Math.min(225, zoom + n)) : 100)
                }
              >
                {n ? (n < 0 ? "−" : "+") : zoom + "%"}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
