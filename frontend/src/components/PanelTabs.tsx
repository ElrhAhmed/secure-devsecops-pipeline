import { summarize } from "../lib/changes";
import type { View } from "../lib/workbench";

export type Panel = "options" | "files";

interface PanelTabsProps {
  panel: Panel;
  view: View | null;
  onChange: (panel: Panel) => void;
}

/** Small screens show the options or the files. */
export function PanelTabs({ panel, view, onChange }: PanelTabsProps) {
  return (
    <div className="panel-tabs" role="group" aria-label="View">
      <button type="button" aria-pressed={panel === "options"} onClick={() => onChange("options")}>
        Options
      </button>
      <button type="button" aria-pressed={panel === "files"} onClick={() => onChange("files")}>
        Files
        {view && view.changes.files.size > 0 && (
          <span className="marked" key={view.revision}>
            {summarize(view.changes)}
          </span>
        )}
      </button>
    </div>
  );
}
