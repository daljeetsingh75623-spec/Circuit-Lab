import DesignTargetsDashboard from "../shared/DesignTargetsDashboard";

export default function DesignTargets({ spec = {}, architecture = {}, simResults = null, onUpdateTargets }) {
  return (
    <DesignTargetsDashboard
      spec={spec}
      architecture={architecture}
      simResults={simResults}
      onUpdateTargets={onUpdateTargets}
    />
  );
}
