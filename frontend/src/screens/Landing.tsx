import { useEffect, useState } from "react";
import { Brand } from "../components/Brand";
import { Segments } from "../components/Choices";
import { ThemeToggle } from "../components/ThemeToggle";
import { Workbench } from "../components/Workbench";
import { STACKS } from "../lib/format";
import { useSite } from "../lib/site";
import { loadDraft, saveDraft, submittable } from "../lib/starter";
import type { Stack, StarterSpec } from "../lib/types";
import { useStarterPreview } from "../lib/useStarterPreview";

const DETECTION = [
  {
    what: "Version",
    python: ".python-version, runtime.txt, Pipfile, pyproject.toml, setup.py",
    node: ".nvmrc, .node-version, engines and volta in package.json",
  },
  {
    what: "Packages",
    python: "requirements.txt, or the lockfile of Poetry, uv or Pipenv",
    node: "The lockfile of npm, Yarn or pnpm",
  },
  {
    what: "Start command",
    python: "Procfile, or the Django, FastAPI or Flask application in the code",
    node: "Procfile, or the scripts in package.json",
  },
  {
    what: "System packages",
    python: "Dependencies that need one, such as psycopg2 and mysqlclient",
    node: "Dependencies that are compiled, such as bcrypt and sqlite3",
  },
  {
    what: "Services",
    python: "Client libraries for PostgreSQL, MySQL and Redis",
    node: "Client libraries for PostgreSQL, MySQL and Redis",
  },
];

export function Landing() {
  const { name, runtimes } = useSite();
  const [spec, setSpec] = useState<StarterSpec>(loadDraft);
  const preview = useStarterPreview(submittable(spec), "Dockerfile");

  useEffect(() => {
    document.title = `${name}: Docker files for Python and Node.js projects`;
  }, [name]);

  function change(changes: Partial<StarterSpec>) {
    const next = { ...spec, ...changes };
    setSpec(next);
    saveDraft(next);
  }

  const range = (stack: Stack) => `${STACKS[stack]} ${runtimes[stack].at(-1)?.version} to ${runtimes[stack][0]?.version}`;

  return (
    <div className="landing">
      <header className="site-header">
        <Brand />
        <nav aria-label="Main">
          <a className="text-button" href="/existing">
            Existing project
          </a>
          <a className="text-button" href="/new">
            New project
          </a>
        </nav>
        <ThemeToggle />
      </header>

      <main>
        <section className="hero">
          <h1>Put your application in Docker</h1>
          <div className="hero-row">
            <p>
              {name} reads a Python or Node.js project, shows how it runs, and writes the Docker files for your computer
              and for production. You read every line before you download it.
            </p>
            <div className="hero-actions">
              <a className="button main large" href="/existing">
                Open a project
              </a>
              <a className="text-button" href="/new">
                Start a new one
              </a>
            </div>
          </div>
        </section>

        <section className="demo" aria-label="Example of a new project">
          <div className="demo-options">
            <Segments
              hideLegend
              legend="Language"
              options={STACKS}
              value={spec.stack}
              onChange={(stack) => change({ stack })}
            />
            <label className="check">
              <input
                type="checkbox"
                checked={spec.postgres}
                onChange={(event) => change({ postgres: event.target.checked })}
              />
              PostgreSQL
            </label>
            <label className="check">
              <input type="checkbox" checked={spec.redis} onChange={(event) => change({ redis: event.target.checked })} />
              Redis
            </label>
          </div>
          <Workbench {...preview} />
        </section>

        <section className="reads">
          <div>
            <h2>What it reads in your project</h2>
            <p>
              Each answer names the file and line it came from. If the files don&apos;t say something, you are asked.
            </p>
          </div>
          <table>
            <thead>
              <tr>
                <th scope="col">Setting</th>
                <th scope="col">Python</th>
                <th scope="col">Node.js</th>
              </tr>
            </thead>
            <tbody>
              {DETECTION.map(({ what, python, node }) => (
                <tr key={what}>
                  <th scope="row">{what}</th>
                  <td data-label="Python">{python}</td>
                  <td data-label="Node.js">{node}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        <section className="facts">
          <h2>Old versions and existing Docker files</h2>
          <div>
            <h3>The version you run today</h3>
            <p>
              {range("python")}, and {range("node")}. If a version no longer gets security fixes, you are told, but it
              isn&apos;t upgraded for you.
            </p>
          </div>
          <div>
            <h3>The Docker files you already have</h3>
            <p>
              A Dockerfile, Compose file or .dockerignore is reviewed. Each problem comes with the reason and, where
              possible, a fix that you can take or leave.
            </p>
          </div>
        </section>

        <section className="limits">
          <h2>What leaves your computer</h2>
          <p>
            Your browser picks the few files that are needed and leaves out .env files and keys. The server reads them
            once, never runs them and stores nothing.
          </p>
          <a className="button main large" href="/existing">
            Open a project
          </a>
        </section>
      </main>

      <footer className="site-footer">
        <Brand />
      </footer>
    </div>
  );
}
