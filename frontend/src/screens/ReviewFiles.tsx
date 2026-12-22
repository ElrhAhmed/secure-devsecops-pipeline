import { useRef, useState } from "react";
import { CheckDialog } from "../components/CheckDialog";
import { Segments } from "../components/Choices";
import { Commands } from "../components/Commands";
import { CloseButton, Dialog } from "../components/Dialog";
import { FindingItem } from "../components/FindingItem";
import { PanelTabs, type Panel } from "../components/PanelTabs";
import { Workbench } from "../components/Workbench";
import { downloadProposal, errorMessage, previewProposal } from "../lib/api";
import { plural } from "../lib/format";
import { useSite } from "../lib/site";
import type { Mode, Proposal, ProposalRequest } from "../lib/types";
import { comparedView } from "../lib/workbench";

const MODES: Record<Mode, string> = { fix: "Correct mine", replace: "Write new ones" };

interface ReviewFilesProps {
  path: string;
  initialRequest: ProposalRequest;
  initialProposal: Proposal;
  onBack: () => void;
}

export function ReviewFiles({ path, initialRequest, initialProposal, onBack }: ReviewFilesProps) {
  const { build_checks: canBuild } = useSite();
  const [request, setRequest] = useState(initialRequest);
  const [proposal, setProposal] = useState(initialProposal);
  const [view, setView] = useState(() => comparedView(null, initialProposal.current, initialProposal.files));
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [panel, setPanel] = useState<Panel>("options");
  const [overlay, setOverlay] = useState<"downloaded" | "check" | null>(null);
  const pending = useRef<AbortController>(null);
  const { findings, current, files } = proposal;
  const { settings, mode } = request;
  const hasOwnFiles = current.length > 0;
  const { port } = settings;

  async function update(next: ProposalRequest) {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    setRequest(next);
    setLoading(true);
    try {
      const updated = await previewProposal(next, controller.signal);
      setProposal(updated);
      setView((shown) => comparedView(shown, updated.current, updated.files));
      setError(null);
    } catch (problem) {
      if (controller.signal.aborted) return;
      setError(errorMessage(problem));
    }
    setLoading(false);
  }

  function toggle(id: string, accepted: boolean) {
    const others = request.declined.filter((other) => other !== id);
    void update({ ...request, declined: accepted ? others : [...others, id] });
  }

  async function download() {
    setFailure(null);
    try {
      await downloadProposal(request);
      setOverlay("downloaded");
    } catch (problem) {
      setFailure(`The files were not downloaded. ${errorMessage(problem)}`);
    }
  }

  const compose = files.find((file) => /compose\.ya?ml$/.test(file.path) && !file.path.includes("production"));
  const production = files.some((file) => file.path === "compose.production.yaml");

  return (
    <main className="editor review" data-panel={panel}>
      <PanelTabs panel={panel} view={view} onChange={setPanel} />
      <div className="inspector">
        <div className="inspector-fields">
          <div>
            <h1>Docker files for {path}</h1>
            <button className="text-button" type="button" onClick={onBack}>
              Back to the settings
            </button>
          </div>

          {hasOwnFiles ? (
            <>
              <div>
                <Segments
                  legend="Your Docker files"
                  options={MODES}
                  value={mode}
                  onChange={(next) => void update({ ...request, mode: next })}
                />
                <p className="hint">
                  {mode === "fix"
                    ? "Your files stay, with the fixes below. Missing files are added."
                    : "New files replace yours. The marked lines show what changes."}
                </p>
              </div>
              <section aria-label="Review">
                <h2>{findings.length > 0 ? plural(findings.length, "problem") : "No known problem was found"}</h2>
                <ul className="findings">
                  {findings.map((finding) => (
                    <FindingItem
                      key={finding.id}
                      finding={finding}
                      accepted={!request.declined.includes(finding.id)}
                      canChoose={mode === "fix"}
                      onToggle={(accepted) => toggle(finding.id, accepted)}
                      onShow={() => {
                        setView((shown) => ({ ...shown, selected: finding.file }));
                        setPanel("files");
                      }}
                    />
                  ))}
                </ul>
              </section>
            </>
          ) : (
            <p>
              The project has no Docker files yet, so {files.length} are added. Nothing else in it changes. Read them
              before you download them.
            </p>
          )}
        </div>

        <div className="inspector-actions">
          {failure && (
            <p className="error-text" role="alert">
              {failure}
            </p>
          )}
          <button className="button main" type="button" disabled={loading} onClick={() => void download()}>
            Download zip
          </button>
          {canBuild && (
            <button className="button" type="button" disabled={loading} onClick={() => setOverlay("check")}>
              Build and test
            </button>
          )}
        </div>
      </div>

      <Workbench
        view={view}
        error={error}
        loading={loading}
        onRetry={() => void update(request)}
        onSelect={(selected) => setView((shown) => ({ ...shown, selected }))}
      />

      {overlay === "check" && (
        <CheckDialog target={{ folder: path, proposal: request }} onClose={() => setOverlay(null)} />
      )}
      {overlay === "downloaded" && (
        <Dialog title="Add the files to your project" onClose={() => setOverlay(null)}>
          <p>
            Run these commands in the folder of the project.
            {hasOwnFiles && " The first one replaces your Docker files, so commit or copy them before."}
          </p>
          <Commands
            label="Add the files and start"
            lines={[`unzip -o ~/Downloads/${settings.name}-docker.zip`, "docker compose up --build"]}
          />
          {port && compose && !(hasOwnFiles && mode === "fix") && <p>Then open http://localhost:{port}.</p>}
          {production && compose && (
            <>
              <p>To try the production image:</p>
              <Commands
                label="Start the production image"
                lines={[`docker compose -f ${compose.path} -f compose.production.yaml up --build`]}
              />
            </>
          )}
          <div className="dialog-actions">
            <CloseButton className="button main" autoFocus>
              Done
            </CloseButton>
          </div>
        </Dialog>
      )}
    </main>
  );
}
