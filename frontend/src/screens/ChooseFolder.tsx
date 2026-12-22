import { useRef } from "react";
import { errorMessage } from "../lib/api";
import { findProjects, readDirectory, readFileList, type Folder } from "../lib/folder";

interface ChooseFolderProps {
  folder: Folder | null;
  busy: boolean;
  error: string | null;
  onChoose: (folder: Folder) => void;
  onOpen: (folder: Folder, project: string) => Promise<void>;
  onError: (message: string) => void;
}

type PickerWindow = Window & { showDirectoryPicker?: () => Promise<FileSystemDirectoryHandle> };

export function ChooseFolder({ folder, busy, error, onChoose, onOpen, onError }: ChooseFolderProps) {
  const input = useRef<HTMLInputElement>(null);
  const projects = folder ? findProjects(folder) : [];

  async function pick() {
    const picker = (window as PickerWindow).showDirectoryPicker;
    if (!picker) return input.current?.click();
    try {
      onChoose(await readDirectory(await picker.call(window)));
    } catch (failure) {
      // Closing the picker is not a problem to report.
      if (failure instanceof DOMException && failure.name === "AbortError") return;
      onError(`The folder couldn't be read. ${errorMessage(failure)}`);
    }
  }

  return (
    <main className="step choose">
      <h1>Choose your project&apos;s folder</h1>
      <p className="lead">
        Pick the folder with package.json, requirements.txt or pyproject.toml. The next page shows how the project runs
        and which file says so.
      </p>

      <button className="button main large" type="button" aria-busy={busy} onClick={() => void pick()}>
        {busy ? "Reading" : folder ? "Choose another folder" : "Choose a folder"}
      </button>
      <input
        ref={input}
        type="file"
        hidden
        data-testid="folder"
        {...{ webkitdirectory: "" }}
        onChange={(event) => {
          const { files } = event.target;
          if (files?.length) onChoose(readFileList(files));
          event.target.value = "";
        }}
      />
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}

      {folder && projects.length > 1 && (
        <section className="project-list">
          <h2>{folder.name} contains several projects. Which one?</h2>
          <ul>
            {projects.slice(0, 30).map((project) => (
              <li key={project}>
                <button type="button" disabled={busy} onClick={() => void onOpen(folder, project)}>
                  {project}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <dl className="privacy">
        <div>
          <dt>Sent to the server</dt>
          <dd>
            Package lists, the first lines of lockfiles, version files, Docker files, and source files that usually
            start an application. They are read once and not stored. Docker files are sent complete, so that they can be
            corrected.
          </dd>
        </div>
        <div>
          <dt>Never sent</dt>
          <dd>
            .env files, private keys, credential files, installed packages and everything else. From .env.example only
            the names are sent. Values that look like passwords are removed from source files first.
          </dd>
        </div>
      </dl>
    </main>
  );
}
