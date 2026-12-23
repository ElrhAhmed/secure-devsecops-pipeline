import { useEffect, useRef, useState } from "react";
import { errorMessage, runCheck } from "../lib/api";
import type { CheckEvent, ProposalRequest, StarterSpec } from "../lib/types";
import { CloseButton, Dialog } from "./Dialog";

const SHOWN_LINES = 400;

type Target = { spec: StarterSpec } | { folder: string; proposal: ProposalRequest };

/** Builds the image on this computer. Only shown when the server allows it. */
export function CheckDialog({ target, onClose }: { target: Target; onClose: () => void }) {
  const [folder, setFolder] = useState("folder" in target ? target.folder : "");
  const [state, setState] = useState<"ready" | "running" | "done">("ready");
  const [log, setLog] = useState<string[]>([]);
  const [result, setResult] = useState<CheckEvent | null>(null);
  const request = useRef<AbortController>(null);
  const output = useRef<HTMLPreElement>(null);

  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => output.current?.scrollTo({ top: output.current.scrollHeight }), [log]);

  async function start() {
    const controller = new AbortController();
    request.current = controller;
    setState("running");
    setLog([]);
    setResult(null);
    const onEvent = (event: CheckEvent) => {
      const { log: line } = event;
      if (line !== undefined) setLog((lines) => [...lines, line].slice(-SHOWN_LINES));
      else setResult(event);
    };
    try {
      if ("spec" in target) await runCheck("/api/checks/starter", target.spec, controller.signal, onEvent);
      else {
        const body = { folder, proposal: target.proposal };
        await runCheck("/api/checks/existing", body, controller.signal, onEvent);
      }
    } catch (error) {
      if (controller.signal.aborted) return;
      setResult({ passed: false, message: errorMessage(error) });
    }
    setState("done");
  }

  return (
    <Dialog title="Build and test on this computer" onClose={onClose}>
      <p>
        Docker builds the production image from a temporary copy, starts it with its services, waits for the health
        check and stops it. This runs the code of the project. Files named .env are not copied.
      </p>
      {"folder" in target && (
        <div className="field">
          <label htmlFor="check-folder">Folder of the project</label>
          <input
            id="check-folder"
            className="input"
            value={folder}
            onChange={(event) => setFolder(event.target.value)}
            disabled={state === "running"}
            aria-describedby="check-folder-hint"
          />
          <p className="hint" id="check-folder-hint">
            Inside the folder that LOCAL_PROJECTS names.
          </p>
        </div>
      )}
      {log.length > 0 && (
        <pre className="check-log" ref={output} tabIndex={0} aria-label="Output">
          {log.join("\n")}
        </pre>
      )}
      <div role="status">
        {state === "running" && <p>Working. The first build can take a few minutes.</p>}
        {result && <p className={result.passed ? "check-passed" : "error-text"}>{result.message}</p>}
      </div>
      <div className="dialog-actions">
        <CloseButton className="button">{state === "running" ? "Stop" : "Close"}</CloseButton>
        <button
          className="button main"
          type="button"
          aria-busy={state === "running"}
          disabled={state === "running" || ("folder" in target && !folder)}
          onClick={() => void start()}
        >
          {state === "done" ? "Test again" : "Build and test"}
        </button>
      </div>
    </Dialog>
  );
}
