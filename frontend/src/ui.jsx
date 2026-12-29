import { useState, useEffect, useRef } from "react";
const paths = {
  plus: "M12 4v16M4 12h16",
  panel: "M3 4h18v16H3zM9 4v16",
  Projects: "M3 6h7l2 2h9v12H3z",
  "Design Studio": "M3 12h4l4-9 4 18 3-9h3",
  Simulation: "M3 19V5m0 14h18M6 15l4-6 4 4 6-9",
  Reports: "M5 3h10l4 4v14H5zM9 11h6m-6 4h6",
  More: "M4 12h1m6 0h1m6 0h1",
  moon: "M21 14A9 9 0 0 1 10 3a8 8 0 0 0 11 11Z",
  play: "M6 4v16l14-8Z",
  edit: "M4 20l5-1L21 7l-4-4L5 15zM14 6l4 4",
  expand: "M4 9V4h5m6 0h5v5m0 6v5h-5M9 20H4v-5",
  download: "M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5",
  spark: "M10 4Q10 13 2 13Q10 13 10 22Q10 13 18 13Q10 13 10 4M19 2v6m-3-3h6",
  send: "M12 20V4M5 11l7-7 7 7",
  clip: "M8 13l8-8a4 4 0 0 1 6 6L11 22a6 6 0 0 1-8-9L14 2M6 16a2 2 0 0 0 3 3l9-9",
  close: "M6 6l12 12M6 18L18 6",
  schem: "M2 12h5l2-5 4 10 2-5h7",
  code: "M7 7l-5 5 5 5M17 7l5 5-5 5M14 4l-4 16",
  sliders: "M3 7h4m4 0h10M3 17h10m4 0h4M7 4h4v6H7zM13 14h4v6h-4z",
};

Object.assign(paths, {
  Home: "M3 10l9-7 9 7v11h-7v-7h-4v7H3Z",
  chat: "M3 4h18v13H8l-5 4Z",
  sun: "M12 1v2m0 18v2M1 12h2m18 0h2M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0",
  chip: "M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3",
  flow: "M3 3h8v8H3zM13 13h8v8h-8zM7 11v6h6",
  arrow: "M4 12h16m-7-7 7 7-7 7",
  bot: "M4 7h16v13H4zM12 3v4m-3 5v2m6-2v2M1 12h3m16 0h3",
});
export function Icon({ name, size = 19 }) {
  return (
    <svg
      className="icon"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name]} />
    </svg>
  );
}
export function Button({ icon, label, children, className = "", ...rest }) {
  return (
    <button
      title={label}
      aria-label={label}
      className={(label ? "circle " : "") + className}
      {...rest}
    >
      {icon && <Icon name={icon} />}
      {children}
    </button>
  );
}
export function Header({ go = () => location.assign("./"), page, reset, eq }) {
  const [light, set] = useState(
    document.documentElement.dataset.theme === "light",
  );
  useEffect(() => {
    function sync() {
      const v = localStorage.circuitLabTheme === "light";
      set(v);
      document.documentElement.dataset.theme = v ? "light" : "dark";
    }
    window.addEventListener("storage", sync);
    window.addEventListener("pageshow", sync);
    return () => {
      window.removeEventListener("storage", sync);
      window.removeEventListener("pageshow", sync);
    };
  }, []);
  const home = page === "Home";
  const links = home
    ? ["Home", "Projects", "Design Studio"]
    : [
        ...(page === "Chat" ? ["Home"] : []),
        "Projects",
        "Design Studio",
        "Simulation",
        "Reports",
        ...(eq ? [] : ["More"]),
      ];
  return (
    <header id="topbar">
      <button className="plain brand" onClick={() => go("Home")}>
        <span className="mark">
          <svg
            width="30"
            height="30"
            viewBox="0 0 32 32"
            fill="none"
            aria-hidden="true"
          >
            <path
              d="M24 5H11L4 12v8l7 7h13"
              stroke="#599eff"
              strokeWidth="3"
              strokeLinejoin="round"
            />
            <path d="M12 16h6l5-5h5" stroke="#c8e0ff" strokeWidth="2.4" />
            <g fill="#81b6ff">
              <circle cx="25" cy="5" r="3" />
              <circle cx="25" cy="27" r="3" />
              <circle cx="12" cy="16" r="3" />
            </g>
          </svg>
        </span>
        Circuit Lab
      </button>
      {page && (
        <nav>
          {links.map((k) => (
            <Button
              key={k}
              icon={k}
              className={page === k ? (home ? "on" : "active") : ""}
              onClick={() => go(k)}
            >
              {k}
            </Button>
          ))}
        </nav>
      )}
      <div className="flex">
        {reset ? (
          <Button className="plain" icon="chat" onClick={reset}>
            New chat
          </Button>
        ) : (
          <span className="local">Local demo</span>
        )}
        <Button
          id="themeSwitch"
          label={"Switch to " + (light ? "dark" : "light") + " theme"}
          icon={light ? "moon" : "sun"}
          onClick={() => {
            document.documentElement.dataset.theme =
              localStorage.circuitLabTheme = light ? "dark" : "light";
            set(!light);
          }}
        />
      </div>
    </header>
  );
}
export function Modal({ title, close, children }) {
  const ref = useRef(null);
  useEffect(() => {
    ref.current.showModal();
  }, []);
  return (
    <dialog id="modal" ref={ref} onCancel={close}>
      <div className="row">
        <h2>{title}</h2>
        <Button icon="close" label="Close" className="plain" onClick={close} />
      </div>
      <section>{children}</section>
    </dialog>
  );
}
