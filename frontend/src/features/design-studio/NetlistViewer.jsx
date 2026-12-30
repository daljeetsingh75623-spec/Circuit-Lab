import { useState } from "react";

function highlightLine(line) {
  const trimmed = line.trim();
  if (trimmed.startsWith("*") || trimmed.startsWith(";")) {
    return <span className="ds-tok-comment">{line}</span>;
  }
  if (trimmed.startsWith(".")) {
    return <span className="ds-tok-directive">{line}</span>;
  }
  const parts = line.split(/(\s+)/);
  return parts.map((part, i) => {
    if (i === 0 && /^[MCVRILQDX]/i.test(part)) {
      return <span key={i} className="ds-tok-device">{part}</span>;
    }
    if (/^[wl]=/i.test(part) || /=/.test(part)) {
      return <span key={i} className="ds-tok-param">{part}</span>;
    }
    return <span key={i}>{part}</span>;
  });
}

export default function NetlistViewer({ netlist = "" }) {
  const [search, setSearch] = useState("");
  const [copied, setCopied] = useState(false);

  const lines = (netlist || "* No netlist available for this revision.").split("\n");
  const query = search.trim().toLowerCase();

  function handleCopy() {
    navigator.clipboard?.writeText(netlist || "");
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  return (
    <div className="ds-netlist-wrap">
      <div className="ds-toolbar-inline">
        <input
          type="search"
          className="ds-search-input"
          placeholder="Search netlist..."
          aria-label="Search netlist"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span className="ds-badge">{lines.length} lines</span>
          <button type="button" className="ds-icon-btn" onClick={handleCopy}>
            {copied ? "Copied ✓" : "Copy Netlist"}
          </button>
        </div>
      </div>

      <div className="ds-netlist-code" role="region" aria-label="SPICE Netlist">
        {lines.map((line, idx) => {
          const isMatch = query && line.toLowerCase().includes(query);
          return (
            <div key={idx} className={`ds-netlist-line ${isMatch ? "match" : ""}`}>
              <span className="ds-ln">{idx + 1}</span>
              <span>{highlightLine(line)}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
