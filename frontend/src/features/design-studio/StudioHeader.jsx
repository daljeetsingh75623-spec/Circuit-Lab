import { Icon } from "../../ui";

export default function StudioHeader({
  circuitName,
  revision,
  revisions = [1],
  onRevisionChange,
  metaLine,
  onBackToChat,
  onOpenArchitecture,
  onRunSimulation,
}) {
  return (
    <section className="ds-header" aria-label="Design Studio Header">
      <div className="ds-header-left">
        <div className="ds-header-top">
          <button
            type="button"
            className="ds-back-btn"
            onClick={onBackToChat}
            title="Back to Chat"
          >
            <Icon name="arrow" size={14} /> Back to Chat
          </button>
          <h1 className="ds-title">{circuitName}</h1>
          <select
            className="ds-rev-select"
            aria-label="Design Revision"
            value={revision}
            onChange={(e) => onRevisionChange?.(Number(e.target.value))}
          >
            {revisions.map((r) => (
              <option key={r} value={r}>
                Rev {r}
              </option>
            ))}
          </select>
        </div>
        {metaLine && <div className="ds-meta">{metaLine}</div>}
      </div>

      <div className="ds-header-actions">
        <button type="button" onClick={onOpenArchitecture}>
          <Icon name="chip" size={16} /> Architecture
        </button>
        <button type="button" className="primary" onClick={onRunSimulation}>
          <Icon name="play" size={16} /> Run Simulation
        </button>
      </div>
    </section>
  );
}
