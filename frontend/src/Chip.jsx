import { useState } from "react";
export default function Chip() {
  const [paused, setPaused] = useState(
    () =>
      sessionStorage.flowPaused === "true" ||
      (sessionStorage.flowPaused !== "false" &&
        matchMedia("(prefers-reduced-motion: reduce)").matches),
  );
  const label = (paused ? "Play" : "Pause") + " current animation";
  return (
    <div className={"chipFlow " + (paused ? "still" : "")}>
      <div
        style={{ display: "contents" }}
        dangerouslySetInnerHTML={{ __html: art }}
      />
      <button
        className="flowToggle"
        onClick={() => {
          sessionStorage.flowPaused = String(!paused);
          setPaused(!paused);
        }}
        aria-label={label}
        title={label}
      >
        <svg
          viewBox="0 0 20 20"
          width="16"
          height="16"
          fill="currentColor"
          aria-hidden="true"
        >
          <path
            d={paused ? "M5 3L17 10 5 17Z" : "M5 3h3v14H5zM12 3h3v14h-3z"}
          />
        </svg>
      </button>
    </div>
  );
}
const art = drawChip();
function drawChip() {
  const point = (x, y, z = 0) =>
    [400 + x - y, 222 + (x + y) * 0.55 - z].map((n) => +n.toFixed(2));
  const route = (pts) => "M" + pts.map((pt) => pt.join(",")).join(" L");
  const layer = (w, z, fill, stroke) => {
    const k = w - 6;
    return (
      '<path d="' +
      route(
        [
          [-w, -k],
          [-k, -w],
          [k, -w],
          [w, -k],
          [w, k],
          [k, w],
          [-k, w],
          [-w, k],
        ].map(([x, y]) => point(x, y, z)),
      ) +
      ' Z" fill="' +
      fill +
      '" stroke="' +
      stroke +
      '"/>'
    );
  };
  let copper = "",
    pins = "",
    metal = "",
    pulses = "",
    devices = "";
  for (let side = 0; side < 4; side++) {
    const transform = (x, y, z = 0) =>
      point(
        ...[
          [x, y],
          [-y, x],
          [-x, -y],
          [y, -x],
        ][side],
        z,
      );
    for (let n = -7; n <= 7; n++) {
      const y = n * 12;
      const start = 135 + (7 - Math.abs(n)) * 6;
      const fan = y * 1.72;
      const end = 267 + ((n + side * 3 + 9) % 5) * 28;
      const board = [
        transform(end, fan),
        transform(start + Math.abs(fan - y), fan),
        transform(start, y),
        transform(124, y),
      ];
      const pin = [
        transform(124, y),
        transform(116, y),
        transform(110, y, 14),
        transform(99, y, 14),
      ];
      const inside = [
        transform(99, y, 25),
        transform(83, y, 25),
        transform(83 - Math.abs(y * 0.38), y * 0.62, 25),
        transform(46, y * 0.62, 25),
      ];
      const [cx, cy] = board[0];
      const color = ["#59baff", "#b798ff", "#53cdff", "#c080ff"][side];
      if (Math.abs(n) < 6)
        copper +=
          '<path d="' +
          route(board) +
          '" stroke="' +
          color +
          '" opacity=".18" stroke-width="7"/><path d="' +
          route(board) +
          '" stroke="' +
          color +
          '" opacity=".86" stroke-width="2.8"/>';
      copper +=
        '<path d="' +
        route(board) +
        '" stroke="#c7d7ff" opacity=".55" stroke-width="1.1"/><circle cx="' +
        cx +
        '" cy="' +
        cy +
        '" r="3.5" fill="#0c1624" stroke="#d7a26b" stroke-width="1.4"/>';
      pins +=
        '<path d="' +
        route(pin) +
        '" stroke="#101824" stroke-width="9"/><path d="' +
        route(pin) +
        '" stroke="url(#alloy)" stroke-width="6.8"/>';
      metal +=
        '<path d="' + route(inside) + '" stroke="#637898" stroke-width="1.3"/>';
      const [a, b] = inside.at(-1);
      metal += '<circle cx="' + a + '" cy="' + b + '" r="1.6" fill="#6793b6"/>';
      if ((n + side) % 2 === 0 && Math.abs(n) < 7) {
        const path = [...board, ...pin.slice(1), ...inside];
        if (side < 2) path.reverse();
        const duration = 1.65 + ((n + side + 10) % 5) * 0.31;
        const delay = -((n + 8) * 0.63 + side * 0.47) % duration;
        pulses +=
          '<g style="--speed:' +
          duration +
          "s;--offset:" +
          delay +
          's" stroke="' +
          color +
          '"><path class="trail" d="' +
          route(path) +
          '" pathLength="100"/><path class="beam" d="' +
          route(path) +
          '" pathLength="100"/><path class="tip" d="' +
          route(path) +
          '" pathLength="100"/></g>';
      }
    }
    // Gold bonding pads, microbumps and the die leads.
    for (let k = -17; k <= 17; k++) {
      for (const row of [86, 89, 92]) {
        const [a, b] = transform(row, k * 4, 25);
        metal +=
          '<ellipse cx="' +
          a +
          '" cy="' +
          b +
          '" rx="1.25" ry=".82" fill="#e2caa0"/>';
      }
      const lead = route([
        transform(36, k * 1.85, 34),
        transform(39, k * 1.85, 26),
        transform(43, k * 1.85, 26),
      ]);
      metal +=
        '<path d="' + lead + '" stroke="url(#alloy)" stroke-width="1.4"/>';
    }
    const [x0, y0] = transform(85, 85, 25);
    metal +=
      '<ellipse cx="' +
      x0 +
      '" cy="' +
      y0 +
      '" rx="7" ry="4.2" fill="#050914" stroke="#465573"/>';
    for (let k = 0; k < 15; k++) {
      const x = 145 + 31 * (k % 4),
        y = 145 + Math.floor(k / 4) * 27;
      const [a, b] = transform(x, y);
      devices +=
        '<ellipse cx="' +
        a +
        '" cy="' +
        b +
        '" rx="4" ry="2.3" stroke="#ba8c54" stroke-width="1.8" fill="#0b1322"/>';
    }
    for (let n = 0; n < 12; n++) {
      const x = 158 + Math.floor(n / 4) * 38,
        y = 121 + (n % 4) * 14;
      devices +=
        '<path d="' +
        route([transform(x, y), transform(x + 14, y)]) +
        '" stroke="url(#alloy)" stroke-width="10"/><path d="' +
        route([transform(x + 3, y), transform(x + 11, y)]) +
        '" stroke="#534239" stroke-width="10"/>';
    }
  }

  return `<svg viewBox="0 0 800 420" role="img" aria-label="Illustration of current pulses moving along board traces, through the chip pins and across the integrated circuit" fill="none">
   <defs>
    <filter id="traceGlow" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="3.5"/></filter>
    <radialGradient id="ambient"><stop stop-color="#244480"/><stop offset="1" stop-color="#0c1016" stop-opacity="0"/></radialGradient>
    <linearGradient id="alloy" x2=".7" y2="1"><stop stop-color="#9f7048"/><stop offset=".42" stop-color="#cedff6"/><stop offset=".7" stop-color="#957252"/><stop offset="1" stop-color="#dae4fa"/></linearGradient>
    <linearGradient id="ceramic" x2=".3" y2="1"><stop stop-color="#253d5c"/><stop offset=".6" stop-color="#101f35"/><stop offset="1" stop-color="#1e3856"/></linearGradient>
    <linearGradient id="glass" x2="1" y2="1"><stop stop-color="#435570"/><stop offset=".55" stop-color="#182334"/><stop offset="1" stop-color="#070e18"/></linearGradient>
    <radialGradient id="fade"><stop offset=".56" stop-color="white"/><stop offset="1" stop-color="white" stop-opacity="0"/></radialGradient>
    <mask id="bounds"><ellipse cx="400" cy="210" rx="405" ry="212" fill="url(#fade)"/></mask>
    <pattern id="pcb" width="40" height="22" patternUnits="userSpaceOnUse"><path d="M0 0L40 22M40 0L0 22" stroke="#263953" stroke-width=".6"/><circle cx="20" cy="11" r="1.2" fill="#45627d"/></pattern>
   </defs>
   <ellipse cx="400" cy="210" rx="395" ry="207" fill="url(#ambient)"/>
   <g mask="url(#bounds)"><path fill="url(#pcb)" opacity=".46" d="M0 0H800V420H0Z"/><g filter="url(#traceGlow)" opacity=".56">${copper}</g>${copper}${devices}</g>
   <g stroke-linejoin="round">${pins}</g>
   ${layer(100, 2, "#090f18", "#42668e")}
   <path d="M206 219V194L400 300L594 194V219L400 325Z" fill="#132237"/>
   <path d="M400 300L594 194V219L400 325Z" fill="#0b1421"/>
   ${layer(100, 19, "#172d46", "#3a5c83")}
   ${layer(100, 25, "url(#ceramic)", "#7195b9")}
   ${layer(94, 25, "#0e1d30", "#355884")}
   ${layer(76, 25, "#182337", "#647289")}
   ${layer(73, 25, "none", "#455e79")}
   ${layer(47, 26, "#0c1421", "#637899")}
   ${metal}
   ${layer(36, 28, "#071122", "#485675")}
   ${layer(36, 33, "#080d18", "#263443")}
   ${layer(36, 36, "url(#glass)", "#586b85")}
   <g transform="translate(400 186) scale(.82 .60)" stroke-linecap="round" stroke-width="5" stroke-linejoin="round">
     <path d="M17 -24H-9L-25 -8V8L-9 24H17" stroke="#c8ddff"/>
     <path d="M-9 0H4L14 -10H25" stroke="#68e3f5"/>
     <g fill="#b9f5ff"><circle cx="17" cy="-24" r="4"/><circle cx="17" cy="24" r="4"/><circle cx="-9" cy="0" r="4"/></g>
   </g>
   <g stroke-linecap="round" stroke-linejoin="round" mask="url(#bounds)">${pulses}</g>
  </svg>
`;
}
