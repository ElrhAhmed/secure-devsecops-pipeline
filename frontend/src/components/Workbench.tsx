import type { View } from "../lib/workbench";
import { CodePane } from "./CodePane";
import { FileTree } from "./FileTree";

const SKELETON_WIDTHS = [38, 62, 0, 47, 71, 55, 0, 33, 66, 58, 44, 0, 52, 36];

interface WorkbenchProps {
  view: View | null;
  error: string | null;
  loading: boolean;
  onRetry: () => void;
  onSelect: (path: string) => void;
}

/** The files and the content of the selected one. */
export function Workbench({ view, error, loading, onRetry, onSelect }: WorkbenchProps) {
  return (
    <div className="workbench" aria-busy={loading}>
      {error && (
        <div className="workbench-error" role="alert">
          <p>
            {view ? "These files don't match your latest settings yet. " : "The files couldn't be loaded. "}
            {error}
          </p>
          <button className="button" type="button" onClick={onRetry}>
            Try again
          </button>
        </div>
      )}
      {view ? (
        <>
          <FileTree view={view} onSelect={onSelect} />
          <CodePane view={view} loading={loading} />
        </>
      ) : (
        !error && (
          <div className="skeleton" role="status">
            <span className="visually-hidden">Loading the files</span>
            {SKELETON_WIDTHS.map((width, index) => (
              <span key={index} style={{ width: `${width}%` }} />
            ))}
          </div>
        )
      )}
    </div>
  );
}
