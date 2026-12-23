# Enterprise DevSecOps Pipeline

A GitLab CI/CD pipeline that checks an application for bugs and security problems before
its image can be released. The application is [Tenon](#the-application-tenon), a web tool that
puts Python and Node.js projects in Docker.

```mermaid
flowchart LR
    A[Merge request] --> B[Lint] --> C[Test] --> D[Security] --> E[Build image] --> F[Scan image]
    F --> G[Publish to ECR] -.-> H[Deploy with Helm]
```

Solid arrows work today. Dotted arrows are planned.

## Pipeline

It runs on every merge request and on `main`. A failed job stops it.

| Stage | What it checks |
|---|---|
| `lint` | Python style with Ruff, TypeScript types and ESLint, Terraform format and tests |
| `test` | Backend tests with pytest, frontend tests with Vitest |
| `security` | Python code with Bandit, packages with pip-audit and `npm audit`, the full Git history with Gitleaks, the Dockerfile with Trivy, the AWS resources with Checkov |
| `build` | Builds the image, starts it and requests a page |
| `container_scan` | Scans that same image with Trivy. HIGH and CRITICAL findings block it, even without a fix |
| `publish` | Only on `main`: sends that same image to AWS ECR, labelled with its commit |

No AWS key is stored in GitLab. The `publish` job uses a role that only the pipeline of `main`
can take on, with temporary credentials.

| Part | Status |
|---|---|
| Checks, image build and image scan | Working |
| AWS registry with Terraform | Working |
| Publishing to ECR | Working |
| Kubernetes and Helm, with health check and rollback | Planned |

## Find your way around

| Path | Content |
|---|---|
| `.gitlab-ci.yml` | The pipeline |
| `Dockerfile` | The image that is scanned and released |
| `compose.yaml` | Runs the application on your computer |
| `infrastructure/terraform/` | The AWS registry and who may publish to it |
| `app/` | Backend, in Python with FastAPI |
| `frontend/` | Interface, in TypeScript with React |
| `tests/` | Backend tests and sample projects |
| `scripts/` | Refresh the pinned versions |

## Run it

With Docker:

```bash
docker compose up --build
```

Open <http://localhost:8000>. If that port is taken, use `HOST_PORT=8080 docker compose up`.
The build check described below needs Docker on the server, so it isn't available this way.

### Without Docker

You need Python 3.14 and Node.js 22.12 or later.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
(cd frontend && npm ci && npm run build)
.venv/bin/python -m uvicorn app.main:app
```

Open <http://localhost:8000>.

## The application: Tenon

Tenon puts Python and Node.js applications in Docker. It works for a new project and for
one that already exists, including old ones.

- **New project:** choose a language and services, read the files, download a small
  application that runs with `docker compose up`.
- **Existing project:** choose its folder. Tenon reads how the project runs and names the
  file and line behind each answer. You correct what is wrong, then download a Dockerfile,
  a Compose file and a `.dockerignore`.
- **Existing Docker files:** each problem is explained and, where possible, fixed. You see
  the change and can decline it.

It covers Python 2.7 and 3.6 to 3.14, Node.js 8 to 26 (even versions), and PostgreSQL,
MySQL and Redis for local work.

### Settings

Set these as environment variables or in a `.env` file.

| Name | Default | Purpose |
|---|---|---|
| `APP_NAME` | `Tenon` | The name shown in the interface |
| `LOCAL_PROJECTS` | not set | Turns on the build check for projects in this folder |

#### Build check

With `LOCAL_PROJECTS=/home/me/projects`, a "Build and test" button appears. It copies the
project to a temporary folder, builds the production image, starts it, waits for the health
check and measures how quickly it stops.

This **runs the project's code**. Use it only on your own computer, and never set it on a
server that other people can reach. The server accepts these requests only through
`localhost`.

### What is sent and stored

The browser picks the files that the detection needs: package lists, the first lines of
lockfiles, version files, Docker files and likely entry files. It leaves out `.env` files,
keys and credentials, and removes values that look like passwords from source files.
Docker files are sent complete, because they come back corrected. A password written in
one of them is therefore sent too.

The server checks the files again, only parses them, and stores nothing.

### Inside the application

| Path | Content |
|---|---|
| `app/starter.py` | New projects |
| `app/existing/` | Upload rules, detection, settings and Docker files for existing projects |
| `app/review/` | Rules for existing Docker files |
| `app/checks.py` | The local build check |
| `app/templates/` | Templates for every generated file |
| `app/data/images.json` | Pinned base images and the end of support of each version |

Detection and generation don't depend on the web server, so another interface can use them.

## Develop

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m uvicorn app.main:app --reload
(cd frontend && npm run dev)
```

| Check | Command |
|---|---|
| Unit tests | `.venv/bin/python -m pytest` |
| Tests with real containers | `.venv/bin/python -m pytest -m docker` |
| Frontend | `npm test`, `npm run lint` and `npm run build` in `frontend/` |
| Browser smoke test | `npm run e2e` in `frontend/`, after a build. It needs Chrome |

The container tests build and start every kind of new project and all projects in
`tests/samples/`. They need several gigabytes of disk space and some minutes.

### Refresh the pinned versions

```bash
python scripts/update_images.py          # base images and support dates
python -m scripts.update_locks           # lockfiles of new projects, needs uv and npm
```

Tenon's own Python packages are listed in `requirements.in` and `requirements-dev.in`. After
a change there, run the command at the top of `requirements.txt` and `requirements-dev.txt`.

## Licence

[Apache License 2.0](LICENSE). The fonts have their own licences in
`frontend/public/licenses/`.
