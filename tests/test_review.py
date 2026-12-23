import json

import pytest
import yaml

from app.existing.proposal import ProposalRequest, propose
from app.review.dockerfile import Dockerfile
from tests.test_containerize import make_settings

BAD_NODE = """\
FROM node:22
WORKDIR /app
COPY . .
RUN npm install
CMD node server.js
"""


def review(content: str, path: str = "Dockerfile", declined=(), mode="fix", **settings):
    request = ProposalRequest(
        settings=make_settings(**settings),
        docker_files=[{"path": path, "content": content}],
        declined=list(declined),
        mode=mode,
    )
    current, files, findings = propose(request)
    assert current[path] == content.replace("\r\n", "\n")
    return files, {finding.id: finding for finding in findings if finding.file == path}


def test_a_typical_dockerfile_is_repaired():
    files, findings = review(BAD_NODE)
    lines = files["Dockerfile"].splitlines()

    assert lines[0].startswith("FROM node:22.") and "@sha256:" in lines[0]
    assert lines[2:5] == [
        "COPY package.json package-lock.json ./",
        "RUN npm ci",
        "COPY . .",
    ]
    assert lines[5] == "USER node"
    assert lines[6].startswith("HEALTHCHECK")
    assert lines[-1] == 'CMD ["node", "server.js"]'
    assert findings["late-install"].line == 3
    assert findings["shell-command"].line == 5


def test_a_repaired_dockerfile_has_no_problems_left():
    files, _ = review(BAD_NODE)
    _, findings = review(files["Dockerfile"])

    assert findings == {}


def test_every_fix_can_be_declined():
    _, findings = review(BAD_NODE)
    files, declined = review(BAD_NODE, declined=findings)

    assert files["Dockerfile"] == BAD_NODE
    assert declined.keys() == findings.keys()


def test_a_fix_shows_only_its_own_change():
    _, findings = review(BAD_NODE)
    finding = findings["root-user"]

    before, after = finding.before.splitlines(), finding.after.splitlines()
    assert [line for line in after if line not in before] == ["USER node"]


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("FROM python:3.11.4-slim\nUSER app", set()),
        ("FROM python:3.11-slim\nUSER app", {"moving-image"}),
        ("FROM ghcr.io/me/base:latest\nUSER app", {"moving-image"}),
        ("ARG V=3\nFROM python:$V\nUSER app", set()),
        ("FROM node:10.24.1\nUSER node", {"unsupported-runtime"}),
        ("FROM node:24.1.0\nUSER root", {"root-user"}),
        ("FROM node:24.1.0\nENV DB_PASSWORD=hunter2\nUSER node", {"secret-in-image"}),
        ("FROM node:24.1.0\nARG NPM_TOKEN\nUSER node", {"secret-in-image"}),
        ("FROM node:24.1.0\nENV API_KEY=\nUSER node", set()),
        ("FROM node:24.1.0\nCOPY .env ./\nUSER node", {"secret-in-image"}),
        ("FROM node:24.1.0\nCOPY .env.example ./\nUSER node", set()),
        ("FROM node:24.1.0\nADD src ./src\nUSER node", {"add-instruction"}),
        ("FROM node:24.1.0\nADD https://x.org/a.tgz /\nUSER node", set()),
        ("FROM node:24.1.0\nRUN npm install -g pm2\nUSER node", set()),
        ("FROM node:24.1.0\nRUN npm install express\nUSER node", set()),
        (
            'FROM node:24.1.0\nUSER node\nCMD ["npm", "run", "dev"]',
            {"development-server"},
        ),
        ("FROM node:24.1.0 AS a\nUSER node\nFROM a", set()),
        ("FROM scratch\nCOPY --from=x /a /a", set()),
    ],
)
def test_dockerfile_rules(content, expected):
    _, findings = review(content + "\n")

    assert findings.keys() - {"no-health-check"} == expected


def test_secret_values_are_not_repeated():
    _, findings = review("FROM node:24.1.0\nENV DB_PASSWORD=hunter2\nUSER node\n")

    assert "hunter2" not in findings["secret-in-image"].model_dump_json(
        include={"title", "why"}
    )


def test_continued_lines_and_comments_are_understood():
    content = (
        "FROM debian:12.1.0\nRUN apt-get update && \\\n  # a comment\n\n"
        "  apt-get install -y curl\nRUN <<EOF\nUSER root\nEOF\nUSER me\n"
    )
    stage = Dockerfile(content).final

    assert [item.name for item in stage.instructions] == ["RUN", "RUN", "USER"]
    files, _ = review(content)
    assert (
        "install -y curl && \\\n    rm -rf /var/lib/apt/lists/*\nRUN <<EOF"
        in (files["Dockerfile"])
    )


@pytest.mark.parametrize(
    "content",
    [
        "",
        "\n",
        "FROM",
        "RUN x",
        "CMD [",
        "FROM a AS a\nFROM a",
        "\\\n\\\n",
        "FROM x\nRUN <<E",
    ],
)
def test_damaged_dockerfiles_are_survived(content):
    review(content)


COMPOSE = """\
version: "3"

services:
  web:
    build: .
    depends_on:
      - db
      - mail
  db:
    image: postgres:16
    ports:
      - 5432:5432  # for my editor
    environment:
      POSTGRES_PASSWORD: hunter2
  mail:
    image: mail:1
"""


def test_a_compose_file_is_repaired():
    files, findings = review(COMPOSE, "docker-compose.yml")
    fixed = files["docker-compose.yml"]
    services = yaml.safe_load(fixed)["services"]

    assert "version" not in yaml.safe_load(fixed)
    assert services["db"]["ports"] == ["127.0.0.1:5432:5432"]
    assert services["db"]["healthcheck"]["test"] == ["CMD", "pg_isready"]
    assert services["web"]["depends_on"] == {
        "db": {"condition": "service_healthy"},
        "mail": {"condition": "service_started"},
    }
    assert "# for my editor" in fixed
    assert findings["written-password"].after is None
    assert "hunter2" not in findings["written-password"].why


@pytest.mark.parametrize("depends_on", ["[db]", "\n      - db\n"])
def test_inline_lists_are_repaired_too(depends_on):
    content = (
        f"services:\n  web:\n    build: .\n    depends_on: {depends_on}\n"
        "  db:\n    image: redis:8\n"
    )
    files, _ = review(content, "compose.yaml")

    web = yaml.safe_load(files["compose.yaml"])["services"]["web"]
    assert web["depends_on"] == {"db": {"condition": "service_healthy"}}


def test_a_layout_that_defeats_a_fix_gets_none():
    content = "services:\n  web:\n    build: .\n    depends_on: [db]\n  db: {image: redis:8}\n"
    files, findings = review(content, "compose.yaml")

    assert files["compose.yaml"] == content
    assert findings["early-start"].after is None


@pytest.mark.parametrize(
    "content",
    [
        "",
        "a: [",
        "services: 3",
        "services: {web: 1}",
        "[" * 5000,
        "services:\n  a: &a\n    image: *a\n",
        "a: &a [x]\nb: &b [*a, *a]\nservices: *b",
        "version: [1]",
    ],
)
def test_damaged_compose_files_are_survived(content):
    review(content, "compose.yaml")


def test_missing_ignores_are_added_once():
    files, _ = review("dist", ".dockerignore")
    again, findings = review(files[".dockerignore"], ".dockerignore")

    assert files[".dockerignore"].startswith("dist\n.git\n")
    assert findings == {}
    assert again[".dockerignore"] == files[".dockerignore"]


def test_windows_line_endings_are_accepted():
    files, _ = review(BAD_NODE.replace("\n", "\r\n"))

    assert "\r" not in files["Dockerfile"]


def test_own_files_are_kept_and_missing_ones_added():
    files, _ = review(BAD_NODE)

    assert files.keys() == {"Dockerfile", "compose.yaml", ".dockerignore"}
    assert yaml.safe_load(files["compose.yaml"])["services"]["app"]["build"] == "."


def test_replacing_uses_the_existing_file_names():
    files, findings = review(COMPOSE, "docker-compose.yml", mode="replace")

    assert files.keys() == {
        "Dockerfile",
        "docker-compose.yml",
        "compose.production.yaml",
        ".dockerignore",
    }
    assert "-f docker-compose.yml" in files["compose.production.yaml"]
    assert findings


def test_api_returns_the_review_and_only_changed_files(client):
    import io
    import zipfile

    body = {
        "settings": json.loads(make_settings().model_dump_json()),
        "docker_files": [{"path": ".dockerignore", "content": "*\n!src\n"}],
    }
    proposal = client.post("/api/existing/preview", json=body).json()
    archive = client.post("/api/existing/archive", json=body)

    assert proposal["findings"] == []
    assert [file["path"] for file in proposal["current"]] == [".dockerignore"]
    names = zipfile.ZipFile(io.BytesIO(archive.content)).namelist()
    assert sorted(names) == ["Dockerfile", "compose.production.yaml", "compose.yaml"]
