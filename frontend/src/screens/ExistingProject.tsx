import { useEffect, useState } from "react";
import { AppHeader } from "../components/AppHeader";
import { detectProject, errorMessage, previewProposal } from "../lib/api";
import { DOCKER_FILES, findProjects, selectFiles, type Folder, type Selection } from "../lib/folder";
import { useSite } from "../lib/site";
import type { ContainerSettings, Detection, Proposal, ProposalRequest, Stack } from "../lib/types";
import { ChooseFolder } from "./ChooseFolder";
import { ConfirmSettings } from "./ConfirmSettings";
import { ReviewFiles } from "./ReviewFiles";

interface Project {
  /** The path from the chosen folder's parent, such as "shop/backend". */
  path: string;
  selection: Selection;
  detection: Detection;
}

interface Review {
  request: ProposalRequest;
  proposal: Proposal;
}

export function ExistingProject() {
  const { name: product } = useSite();
  const [folder, setFolder] = useState<Folder | null>(null);
  const [project, setProject] = useState<Project | null>(null);
  const [review, setReview] = useState<Review | null>(null);
  const [settings, setSettings] = useState<ContainerSettings | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const step = review ? "Review the files" : project ? "Confirm the settings" : "Choose a project";

  useEffect(() => {
    document.title = `${step} - ${product}`;
  }, [step, product]);

  async function open(chosen: Folder, inner: string) {
    setBusy(true);
    setError(null);
    try {
      const path = [chosen.name, inner].filter(Boolean).join("/");
      const selection = await selectFiles(chosen, inner);
      const detection = await detectProject(path.split("/").at(-1) ?? path, selection.files, null);
      setProject({ path, selection, detection });
      setSettings(detection.settings);
    } catch (failure) {
      setError(errorMessage(failure));
    }
    setBusy(false);
  }

  function choose(chosen: Folder) {
    setFolder(chosen);
    const projects = findProjects(chosen);
    if (projects.length === 1) void open(chosen, projects[0] ?? "");
  }

  async function changeStack(stack: Stack) {
    if (!project) return;
    const name = project.path.split("/").at(-1) ?? project.path;
    const detection = await detectProject(name, project.selection.files, stack);
    setProject({ ...project, detection });
    setSettings(detection.settings);
  }

  async function createFiles(confirmed: ContainerSettings) {
    if (!project) return;
    const docker_files = project.selection.files.filter(({ path }) => DOCKER_FILES.test(path));
    const request: ProposalRequest = { settings: confirmed, docker_files, mode: "fix", declined: [] };
    const proposal = await previewProposal(request);
    setSettings(confirmed);
    setReview({ request, proposal });
  }

  function startAgain() {
    setFolder(null);
    setProject(null);
    setError(null);
  }

  return (
    <div className="app">
      <AppHeader />
      {review && project ? (
        <ReviewFiles
          path={project.path}
          initialRequest={review.request}
          initialProposal={review.proposal}
          onBack={() => setReview(null)}
        />
      ) : project && settings ? (
        <ConfirmSettings
          // Another language brings new answers, so the form starts again.
          key={project.detection.settings.stack}
          path={project.path}
          detection={project.detection}
          selection={project.selection}
          initialSettings={settings}
          onStackChange={changeStack}
          onConfirm={createFiles}
          onBack={startAgain}
        />
      ) : (
        <ChooseFolder folder={folder} busy={busy} error={error} onChoose={choose} onOpen={open} onError={setError} />
      )}
    </div>
  );
}
