import { NO_CHANGES, compareFiles, mostRelevantChange, type Changes } from "./changes";
import type { PreviewFile } from "./types";

/** The files on screen, and what they are compared with. */
export interface View {
  files: PreviewFile[];
  before: PreviewFile[];
  changes: Changes;
  selected: string;
  /** Increases when the files change, so that their animations start again. */
  revision: number;
}

const exists = (files: PreviewFile[], path: string) => files.some((file) => file.path === path);

export function firstView(files: PreviewFile[], start: string): View {
  const selected = exists(files, start) ? start : (files[0]?.path ?? "");
  return { files, before: [], changes: NO_CHANGES, selected, revision: 0 };
}

/** Compares with the files that were on screen, and opens the one that changed most clearly. */
export function nextView(view: View, files: PreviewFile[], marksChanges: boolean): View {
  const next = { ...view, files, before: view.files, revision: view.revision + 1 };
  if (!marksChanges) return { ...next, changes: NO_CHANGES };

  const changes = compareFiles(view.files, files);
  const relevant = mostRelevantChange(changes);
  const keepsFile = changes.files.has(view.selected) && (!relevant || changes.files.get(relevant)?.kind !== "new");
  const fallback = exists(files, view.selected) ? view.selected : "Dockerfile";
  return { ...next, changes, selected: keepsFile ? view.selected : (relevant ?? fallback) };
}

/** Compares with the files that the project already has. */
export function comparedView(view: View | null, current: PreviewFile[], files: PreviewFile[]): View {
  const selected = view && exists(files, view.selected) ? view.selected : (current[0]?.path ?? "Dockerfile");
  return {
    files,
    before: current,
    // Without files of its own everything is new, and marking it all would say nothing.
    changes: current.length > 0 ? compareFiles(current, files) : NO_CHANGES,
    selected: exists(files, selected) ? selected : (files[0]?.path ?? ""),
    revision: (view?.revision ?? 0) + 1,
  };
}
