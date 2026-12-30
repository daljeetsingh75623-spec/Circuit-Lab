export default function SchematicToolbar({
  zoom,
  onZoomIn,
  onZoomOut,
  onReset,
  onFit,
}) {
  return (
    <div className="ds-zoom-bar" aria-label="Schematic Zoom Controls">
      <button type="button" onClick={onZoomOut} title="Zoom Out" aria-label="Zoom Out">
        −
      </button>
      <span>{Math.round(zoom * 100)}%</span>
      <button type="button" onClick={onZoomIn} title="Zoom In" aria-label="Zoom In">
        +
      </button>
      <button type="button" onClick={onReset} title="Reset Zoom">
        Reset
      </button>
      <button type="button" onClick={onFit} title="Fit to Screen">
        Fit
      </button>
    </div>
  );
}
