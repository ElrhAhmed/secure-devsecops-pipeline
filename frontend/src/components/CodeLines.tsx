import type { CSSProperties } from "react";
import type { DiffLine } from "../lib/changes";
import type { Token } from "../lib/types";

const LAST_STAGGERED_LINE = 18;

interface CodeLinesProps {
  lines: Token[][];
  removedLines?: Token[][];
  diff?: DiffLine[];
}

export function CodeLines({ lines, removedLines = [], diff }: CodeLinesProps) {
  const rows = diff ?? lines.map((_, index): DiffLine => ({ kind: "same", index }));
  let staggered = 0;
  return (
    <ol className="lines">
      {rows.map(({ kind, index }, position) => {
        const tokens = (kind === "removed" ? removedLines : lines)[index] ?? [];
        const order = kind === "added" ? Math.min(staggered++, LAST_STAGGERED_LINE) : 0;
        return (
          <li
            key={position}
            className={kind === "same" ? undefined : kind}
            style={kind === "added" ? ({ "--order": order } as CSSProperties) : undefined}
            aria-hidden={kind === "removed" || undefined}
          >
            {tokens.map(([style, text], token) => (
              <span key={token} className={style || undefined}>
                {text}
              </span>
            ))}
          </li>
        );
      })}
    </ol>
  );
}
