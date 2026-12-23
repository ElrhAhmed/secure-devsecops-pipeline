import type { PreviewFile } from "./types";

export interface DiffLine {
  kind: "same" | "added" | "removed";
  /** Position in the new file, or in the old one for removed lines. */
  index: number;
}

export interface FileChange {
  kind: "new" | "edited";
  added: number;
  removed: number;
}

export interface Changes {
  files: ReadonlyMap<string, FileChange>;
  removedFiles: number;
}

/** Lockfiles are too long to compare, and nobody reads the difference. */
export const isLockfile = (path: string) => /(^uv\.lock|^package-lock\.json)$/.test(path);

export const NO_CHANGES: Changes = { files: new Map(), removedFiles: 0 };

/** The number of lines, without the empty string after the last line break. */
export function lineCount(content: string): number {
  return content.split("\n").length - (content.endsWith("\n") ? 1 : 0);
}

/** Line-by-line difference, based on the longest common subsequence. */
export function diffLines(before: string, after: string): DiffLine[] {
  const old = before.split("\n");
  const current = after.split("\n");
  const width = current.length + 1;
  const lengths = new Uint16Array((old.length + 1) * width);
  const at = (i: number, j: number) => lengths[i * width + j] ?? 0;

  for (let i = old.length - 1; i >= 0; i--) {
    for (let j = current.length - 1; j >= 0; j--) {
      lengths[i * width + j] = old[i] === current[j] ? at(i + 1, j + 1) + 1 : Math.max(at(i + 1, j), at(i, j + 1));
    }
  }

  const result: DiffLine[] = [];
  let i = 0;
  let j = 0;
  while (i < old.length || j < current.length) {
    if (i < old.length && j < current.length && old[i] === current[j]) {
      result.push({ kind: "same", index: j++ });
      i++;
    } else if (i < old.length && (j === current.length || at(i + 1, j) >= at(i, j + 1))) {
      result.push({ kind: "removed", index: i++ });
    } else {
      result.push({ kind: "added", index: j++ });
    }
  }
  return result;
}

export function compareFiles(before: PreviewFile[], after: PreviewFile[]): Changes {
  const previous = new Map(before.map((file) => [file.path, file.content]));
  const files = new Map<string, FileChange>();
  for (const { path, content } of after) {
    const old = previous.get(path);
    if (old === undefined) {
      files.set(path, { kind: "new", added: lineCount(content), removed: 0 });
    } else if (old !== content && isLockfile(path)) {
      files.set(path, { kind: "edited", added: 0, removed: 0 });
    } else if (old !== content) {
      const diff = diffLines(old, content);
      const count = (kind: DiffLine["kind"]) => diff.filter((line) => line.kind === kind).length;
      files.set(path, { kind: "edited", added: count("added"), removed: count("removed") });
    }
  }
  const paths = new Set(after.map((file) => file.path));
  return { files, removedFiles: before.filter((file) => !paths.has(file.path)).length };
}

export function summarize({ files, removedFiles }: Changes): string {
  const count = (kind: FileChange["kind"]) => [...files.values()].filter((change) => change.kind === kind).length;
  const parts = [
    [count("new"), "added"],
    [count("edited"), "changed"],
    [removedFiles, "removed"],
  ] as const;
  return parts
    .filter(([number]) => number > 0)
    .map(([number, verb]) => `${number} ${verb}`)
    .join(", ");
}

/** The file that best shows what the last choice did. */
export function mostRelevantChange({ files }: Changes): string | undefined {
  const paths = [...files.keys()].filter((path) => !isLockfile(path));
  const isNew = (path: string) => files.get(path)?.kind === "new";
  return paths.find((path) => isNew(path) && /\.(py|js)$/.test(path)) ?? paths.find(isNew) ?? paths[0];
}
