import { useState, useRef } from "react";
import StudioTabs from "./StudioTabs";
import SchematicViewer from "./SchematicViewer";
import NetlistViewer from "./NetlistViewer";
import ComponentsTable from "./ComponentsTable";
import ConnectivityPanel from "./ConnectivityPanel";
import DesignTargets from "./DesignTargets";
import StudioCopilot from "./StudioCopilot";

function triggerDownload(filename, content, mime = "text/plain;charset=utf-8") {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function StudioWorkspace({
  spec,
  architecture,
  revision,
  onRunSimulation,
  simulation,
}) {
  const [activeTab, setActiveTab] = useState("schematic");
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [selectedDevice, setSelectedDevice] = useState(null);
  const [selectedNode, setSelectedNode] = useState(null);
  const [fitTrigger, setFitTrigger] = useState(0);
  const svgRef = useRef(null);

  const devices = architecture?.devices || [];
  const netlist = architecture?.netlist || "";

  function handleDownload() {
    if (activeTab === "schematic") {
      if (!svgRef.current) return;
      const serializer = new XMLSerializer();
      const svgStr = serializer.serializeToString(svgRef.current);
      triggerDownload(`schematic-rev-${revision}.svg`, svgStr, "image/svg+xml;charset=utf-8");
    } else if (activeTab === "netlist") {
      triggerDownload(`netlist-rev-${revision}.cir`, netlist);
    } else {
      const header = "Component ID,Model,Width (m),Length (m),Value,Nodes\n";
      const rows = devices
        .map((d) =>
          [
            d.id,
            d.model || "",
            d.width_m ?? "",
            d.length_m ?? "",
            d.value ?? "",
            `"${Object.values(d.pins || {}).join(" ")}"`,
          ].join(","),
        )
        .join("\n");
      triggerDownload(`components-rev-${revision}.csv`, header + rows, "text/csv;charset=utf-8");
    }
  }

  return (
    <div className="ds-layout">
      <div className="ds-left">
        <section
          className={`ds-workspace ${isFullscreen ? "ds-fullscreen" : ""}`}
          aria-label="Main Circuit Workspace"
        >
          <StudioTabs
            activeTab={activeTab}
            onTabChange={setActiveTab}
            onDownload={handleDownload}
            onToggleFullscreen={() => setIsFullscreen((f) => !f)}
            isFullscreen={isFullscreen}
            onFitToScreen={() => setFitTrigger((n) => n + 1)}
          />

          {activeTab === "schematic" && (
            <SchematicViewer
              architecture={architecture}
              spec={spec}
              selectedDevice={selectedDevice}
              selectedNode={selectedNode}
              onSelectDevice={setSelectedDevice}
              onSelectNode={setSelectedNode}
              svgRef={svgRef}
              fitTrigger={fitTrigger}
            />
          )}

          {activeTab === "netlist" && <NetlistViewer netlist={netlist} />}

          {activeTab === "components" && (
            <ComponentsTable
              devices={devices}
              selectedDevice={selectedDevice}
              onSelectDevice={setSelectedDevice}
              onLocateInSchematic={() => setActiveTab("schematic")}
            />
          )}
        </section>

        <ConnectivityPanel
          devices={devices}
          selectedNode={selectedNode}
          selectedDevice={selectedDevice}
          onSelectNode={(n) => {
            setSelectedNode(n);
            setSelectedDevice(null);
          }}
          onSelectDevice={(d) => {
            setSelectedDevice(d);
            setSelectedNode(null);
          }}
        />

        <DesignTargets spec={spec} architecture={architecture} />
      </div>

      <div className="ds-right">
        <StudioCopilot
          spec={spec}
          architecture={architecture}
          revision={revision}
          simulation={simulation}
          onRunSimulation={onRunSimulation}
        />
      </div>
    </div>
  );
}
