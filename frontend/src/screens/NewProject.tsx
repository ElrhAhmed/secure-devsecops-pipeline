import { useEffect, useState } from "react";
import { AppHeader } from "../components/AppHeader";
import { CheckDialog } from "../components/CheckDialog";
import { Option, Segments } from "../components/Choices";
import { Commands } from "../components/Commands";
import { CloseButton, Dialog } from "../components/Dialog";
import { PanelTabs, type Panel } from "../components/PanelTabs";
import { Workbench } from "../components/Workbench";
import { downloadStarter, errorMessage } from "../lib/api";
import { STACKS } from "../lib/format";
import { useSite } from "../lib/site";
import { loadDraft, nameProblem, saveDraft, submittable, tidyDescription, tidyName } from "../lib/starter";
import type { StarterSpec } from "../lib/types";
import { useStarterPreview } from "../lib/useStarterPreview";

type Overlay = { kind: "downloaded" | "check"; spec: StarterSpec };

export function NewProject() {
  const { name: product, build_checks: canBuild } = useSite();
  const [spec, setSpec] = useState(loadDraft);
  const [panel, setPanel] = useState<Panel>("options");
  const [overlay, setOverlay] = useState<Overlay | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [downloading, setDownloading] = useState(false);
  const preview = useStarterPreview(submittable(spec), "Dockerfile");
  const problem = nameProblem(spec.name.replace(/-+$/, ""));

  useEffect(() => saveDraft(spec), [spec]);
  useEffect(() => {
    document.title = `New project - ${product}`;
  }, [product]);

  const change = (changes: Partial<StarterSpec>) => setSpec((current) => ({ ...current, ...changes }));

  function withValidSpec(action: (ready: StarterSpec) => void) {
    const ready = submittable(spec);
    if (ready) return action(ready);
    setPanel("options");
    requestAnimationFrame(() => document.getElementById("name")?.focus());
  }

  async function download(ready: StarterSpec) {
    if (downloading) return;
    setDownloading(true);
    setFailure(null);
    try {
      await downloadStarter(ready);
      setOverlay({ kind: "downloaded", spec: ready });
    } catch (error) {
      setFailure(`The project was not downloaded. ${errorMessage(error)}`);
    }
    setDownloading(false);
  }

  return (
    <div className="app">
      <AppHeader />
      <main className="editor" data-panel={panel}>
        <h1 className="visually-hidden">New project</h1>
        <PanelTabs panel={panel} view={preview.view} onChange={setPanel} />

        <form
          className="inspector"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            withValidSpec((ready) => void download(ready));
          }}
        >
          <div className="inspector-fields">
            <div className="field">
              <label htmlFor="name">Name</label>
              <input
                id="name"
                className="input name-input"
                value={spec.name}
                onChange={(event) => {
                  const input = event.target;
                  const caret = tidyName(input.value.slice(0, input.selectionStart ?? input.value.length)).length;
                  change({ name: tidyName(input.value) });
                  requestAnimationFrame(() => input.setSelectionRange(caret, caret));
                }}
                maxLength={40}
                autoComplete="off"
                autoCapitalize="none"
                spellCheck={false}
                aria-invalid={problem !== null}
                aria-describedby="name-hint"
              />
              <p id="name-hint" className={problem ? "hint error-text" : "hint"} role={problem ? "alert" : undefined}>
                {problem ?? "Used for the folder and the image."}
              </p>
            </div>

            <div className="field">
              <label htmlFor="description">
                Description <span className="optional">optional</span>
              </label>
              <input
                id="description"
                className="input"
                value={spec.description}
                onChange={(event) => change({ description: tidyDescription(event.target.value) })}
                maxLength={160}
                autoComplete="off"
              />
            </div>

            <Segments legend="Language" options={STACKS} value={spec.stack} onChange={(stack) => change({ stack })} />

            <fieldset>
              <legend>Services</legend>
              <Option
                type="checkbox"
                name="postgres"
                label="PostgreSQL"
                note="A database with a named volume"
                checked={spec.postgres}
                onChange={(postgres) => change({ postgres })}
              />
              <Option
                type="checkbox"
                name="redis"
                label="Redis"
                note="A cache with a named volume"
                checked={spec.redis}
                onChange={(redis) => change({ redis })}
              />
              <p className="hint">The application starts when its services are ready, and /ready checks them.</p>
            </fieldset>
          </div>

          <div className="inspector-actions">
            {failure && (
              <p className="error-text" role="alert">
                {failure}
              </p>
            )}
            <button className="button main" type="submit" aria-busy={downloading}>
              {downloading ? "Preparing" : "Download zip"}
            </button>
            {canBuild && (
              <button
                className="button"
                type="button"
                onClick={() => withValidSpec((ready) => setOverlay({ kind: "check", spec: ready }))}
              >
                Build and test
              </button>
            )}
          </div>
        </form>

        <Workbench {...preview} />
      </main>

      {overlay?.kind === "check" && <CheckDialog target={{ spec: overlay.spec }} onClose={() => setOverlay(null)} />}
      {overlay?.kind === "downloaded" && (
        <Dialog title={`Downloaded ${overlay.spec.name}.zip`} onClose={() => setOverlay(null)}>
          <p>Run these commands where you saved it. Then open http://localhost:8000.</p>
          <Commands
            label="Start the project"
            lines={[`unzip ${overlay.spec.name}.zip`, `cd ${overlay.spec.name}`, "docker compose up --build"]}
          />
          <p>The README explains the tests, new packages and the production image.</p>
          <div className="dialog-actions">
            <CloseButton className="button main" autoFocus>
              Done
            </CloseButton>
          </div>
        </Dialog>
      )}
    </div>
  );
}
