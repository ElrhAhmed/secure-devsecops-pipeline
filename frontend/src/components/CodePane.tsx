import { useLayoutEffect, useMemo, useRef } from "react";
import { diffLines, isLockfile, lineCount, summarize } from "../lib/changes";
import { plural } from "../lib/format";
import type { PreviewFile, Token } from "../lib/types";
import type { View } from "../lib/workbench";
import { CodeLines } from "./CodeLines";
import { CopyButton } from "./CopyButton";

const LINE_HEIGHT = 21;
const CONTEXT = 3 * LINE_HEIGHT;

function linesOf({ content, lines }: PreviewFile): Token[][] {
  return lines ?? content.replace(/\n$/, "").split("\n").map((line): Token[] => [["", line]]);
}

export function CodePane({ view, loading }: { view: View; loading: boolean }) {
  const { files, before, changes, selected, revision } = view;
  const scroller = useRef<HTMLDivElement>(null);
  const shown = useRef({ selected, revision });
  const file = files.find(({ path }) => path === selected);
  const previous = before.find(({ path }) => path === selected);
  const change = changes.files.get(selected);
  const lines = useMemo(() => (file ? linesOf(file) : []), [file]);
  const removedLines = useMemo(() => (previous ? linesOf(previous) : []), [previous]);

  const diff = useMemo(() => {
    if (!file || !change || isLockfile(file.path)) return undefined;
    if (change.kind === "new") return lines.map((_, index) => ({ kind: "added" as const, index }));
    // The highlighted lines leave out the empty string after the last line break.
    return diffLines(previous?.content ?? "", file.content).filter(
      ({ kind, index }) => index < (kind === "removed" ? removedLines : lines).length,
    );
  }, [file, previous, change, lines, removedLines]);

  useLayoutEffect(() => {
    const onlyRenamed = shown.current.selected === selected && shown.current.revision !== revision && !diff;
    shown.current = { selected, revision };
    if (onlyRenamed) return;
    const firstChange = Math.max(0, diff?.findIndex(({ kind }) => kind !== "same") ?? 0);
    scroller.current?.scrollTo({ top: Math.max(0, firstChange * LINE_HEIGHT - CONTEXT), left: 0 });
  }, [selected, revision, diff]);

  if (!file) return null;
  return (
    <section className="code-pane" aria-label="File content">
      <header className="code-header">
        <span className="code-path">{selected}</span>
        <span className="code-status" role="status">
          {loading ? (
            <span className="late">Updating</span>
          ) : (
            summarize(changes) || plural(lineCount(file.content), "line")
          )}
        </span>
        <CopyButton text={file.content} label={`Copy ${selected}`} />
      </header>
      <div className="code-scroll" ref={scroller} tabIndex={0} role="region" aria-label={selected}>
        <CodeLines
          key={`${selected}:${revision}`}
          lines={lines}
          removedLines={removedLines}
          {...(diff && { diff })}
        />
      </div>
    </section>
  );
}
