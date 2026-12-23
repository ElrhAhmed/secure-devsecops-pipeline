import type { ReactNode } from "react";
import type { Evidence } from "../lib/types";
import { Prose } from "./Prose";

interface AnswerProps {
  /** The id of the control, which the label and the hint belong to. */
  id: string;
  label: string;
  evidence?: Evidence | undefined;
  hint?: string | undefined;
  error?: string | undefined;
  /** A group of controls has a legend instead of a label. */
  isGroup?: boolean;
  children: ReactNode;
}

const STATUS = { found: "Found", check: "Please check", missing: "Needed" };

/** One setting, with the file that it was read from. */
export function Answer({ id, label, evidence, hint, error, isGroup = false, children }: AnswerProps) {
  const status = evidence?.status ?? "found";
  const place = evidence?.file && `${evidence.file}${evidence.line ? `, line ${evidence.line}` : ""}`;
  const content = (
    <>
      <div className="answer-control">
        {children}
        {error && (
          <p className="hint error-text" id={`${id}-error`} role="alert">
            {error}
          </p>
        )}
      </div>
      <div className="answer-evidence" id={`${id}-hint`}>
        {evidence && (place || status !== "found") && (
          <p>
            <strong>{STATUS[status]}</strong>
            {place && (
              <>
                {status === "found" ? " in " : ": "}
                <code>{place}</code>
              </>
            )}
          </p>
        )}
        {evidence?.note && (
          <p>
            <Prose text={evidence.note} />
          </p>
        )}
        {hint && <p>{hint}</p>}
      </div>
    </>
  );
  return isGroup ? (
    <fieldset className="answer" data-status={status} aria-describedby={`${id}-hint`}>
      <legend>{label}</legend>
      {content}
    </fieldset>
  ) : (
    <div className="answer" data-status={status}>
      <label htmlFor={id}>{label}</label>
      {content}
    </div>
  );
}
