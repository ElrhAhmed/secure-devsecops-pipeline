import { useMemo } from "react";
import { diffLines } from "../lib/changes";
import type { Finding } from "../lib/types";
import { Prose } from "./Prose";

interface FindingItemProps {
  finding: Finding;
  accepted: boolean;
  /** Fixes can only be chosen while the project's own files are kept. */
  canChoose: boolean;
  onToggle: (accepted: boolean) => void;
  onShow: () => void;
}

export function FindingItem({ finding, accepted, canChoose, onToggle, onShow }: FindingItemProps) {
  const { title, why, file, line, before, after } = finding;
  const changed = useMemo(() => {
    if (before === null || after === null) return [];
    const [old, current] = [before.split("\n"), after.split("\n")];
    return diffLines(before, after)
      .filter(({ kind }) => kind !== "same")
      .map(({ kind, index }) => ({ kind, text: (kind === "removed" ? old : current)[index] ?? "" }));
  }, [before, after]);

  return (
    <li className="finding">
      <h3>{title}</h3>
      <button className="text-button" type="button" onClick={onShow}>
        {file}, line {line}
      </button>
      <p>
        <Prose text={why} />
      </p>
      {changed.length > 0 ? (
        <>
          <pre className="hunk" tabIndex={0} aria-label={`Fix for: ${title}`}>
            {changed.map(({ kind, text }, index) => (
              <span key={index} className={kind}>
                <span aria-hidden="true">{kind === "added" ? "+ " : "− "}</span>
                <span className="visually-hidden">{kind === "added" ? "Added: " : "Removed: "}</span>
                {text}
                {"\n"}
              </span>
            ))}
          </pre>
          {canChoose && (
            <label className="check">
              <input type="checkbox" checked={accepted} onChange={(event) => onToggle(event.target.checked)} />
              Use this fix
            </label>
          )}
        </>
      ) : (
        <p className="by-hand">This one needs your decision, so nothing is changed.</p>
      )}
    </li>
  );
}
