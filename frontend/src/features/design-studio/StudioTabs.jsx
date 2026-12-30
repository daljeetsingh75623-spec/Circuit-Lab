import { Icon } from "../../ui";

const TABS = [
  { id: "schematic", label: "Schematic" },
  { id: "netlist", label: "Netlist" },
  { id: "components", label: "Components" },
];

export default function StudioTabs({
  activeTab,
  onTabChange,
  onDownload,
  onToggleFullscreen,
  isFullscreen,
  onFitToScreen,
}) {
  const downloadLabel =
    activeTab === "schematic"
      ? "Download SVG"
      : activeTab === "netlist"
        ? "Download .cir"
        : "Download CSV";

  return (
    <div className="ds-tabs-bar">
      <div className="ds-tabs" role="tablist" aria-label="Circuit Workspace Tabs">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={activeTab === t.id}
            className={`ds-tab ${activeTab === t.id ? "active" : ""}`}
            onClick={() => onTabChange(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="ds-tab-controls">
        {activeTab === "schematic" && (
          <button
            type="button"
            className="ds-icon-btn"
            onClick={onFitToScreen}
            title="Fit to Screen"
          >
            Fit to Screen
          </button>
        )}
        <button
          type="button"
          className="ds-icon-btn"
          onClick={onDownload}
          title={downloadLabel}
        >
          <Icon name="download" size={15} /> {downloadLabel}
        </button>
        <button
          type="button"
          className="ds-icon-btn"
          onClick={onToggleFullscreen}
          title={isFullscreen ? "Exit Fullscreen" : "Fullscreen"}
        >
          <Icon name="expand" size={15} />{" "}
          {isFullscreen ? "Exit Fullscreen" : "Fullscreen"}
        </button>
      </div>
    </div>
  );
}
