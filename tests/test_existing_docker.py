"""The files for existing projects have to work, also for old ones."""

import asyncio
import shutil

import pytest

from app.checks import check_project
from app.existing.containerize import render_containers
from app.existing.proposal import ProposalRequest, propose
from app.images import Service
from tests.containers import running, write_files
from tests.samples import SAMPLES, confirm, detect_files, read_sample

pytestmark = pytest.mark.docker

NAMES = sorted(path.name for path in SAMPLES.iterdir())
ANSWERS = {"script-bare": {"version": "3.9"}}
PRODUCTION = ("compose.yaml", "compose.production.yaml")


def prepare(name, folder):
    shutil.copytree(SAMPLES / name, folder, dirs_exist_ok=True)
    return confirm(detect_files(read_sample(name), name), **ANSWERS.get(name, {}))


@pytest.fixture(autouse=True)
def any_free_port(monkeypatch):
    monkeypatch.setenv("HOST_PORT", "0")


@pytest.mark.parametrize("name", NAMES)
def test_production(name, tmp_path):
    settings = prepare(name, tmp_path)
    write_files(tmp_path, render_containers(settings))
    with running(tmp_path, *PRODUCTION) as containers:
        if settings.port:
            containers.wait_for(settings.port, "/", "sample works")
        if not settings.static_folder:
            assert containers.run("exec", "app", "id", "-u") == "1000"
        assert containers.seconds_to_stop() < 5


@pytest.mark.parametrize("name", [name for name in NAMES if name != "typescript-yarn"])
def test_development(name, tmp_path):
    settings = prepare(name, tmp_path)
    write_files(tmp_path, render_containers(settings))
    with running(tmp_path) as containers:
        if settings.port:
            containers.wait_for(settings.port, "/", "sample works")


def test_mysql(tmp_path):
    """No sample uses MySQL, so this checks the service with its own client."""
    settings = prepare("script-bare", tmp_path)
    settings = settings.model_copy(update={"services": [Service.MYSQL]})
    write_files(tmp_path, render_containers(settings))
    with running(tmp_path) as containers:
        login = ["mysql", "--host=127.0.0.1", "--user=app", "--password=development"]
        query = ["app", "--execute=SELECT 41 + 1"]
        assert "42" in containers.run("exec", "mysql", *login, *query)


def test_repaired_files(tmp_path):
    """The automatic fixes have to leave files that still work."""
    settings = prepare("express-node10", tmp_path)
    own = {
        "Dockerfile": "FROM node:10\nWORKDIR /app\nCOPY . .\nRUN npm install\n"
        "EXPOSE 3000\nCMD node server.js\n",
        "docker-compose.yml": 'version: "3"\nservices:\n  app:\n    build: .\n'
        "    ports:\n      - 3000\n    depends_on:\n      - cache\n"
        "  cache:\n    image: redis:8.12.2-trixie\n    ports:\n      - 6379\n",
    }
    listed = [{"path": path, "content": content} for path, content in own.items()]
    _, files, findings = propose(
        ProposalRequest(settings=settings, docker_files=listed)
    )
    assert {"root-user", "early-start", "late-install"} <= {f.id for f in findings}

    write_files(tmp_path, files)
    with running(tmp_path, "docker-compose.yml") as containers:
        assert containers.get(3000, "/") == (200, "sample works")
        assert containers.run("exec", "app", "id", "-u") == "1000"


def run_check(files, name):
    async def collect():
        return [
            event
            async for event in check_project(files, list(PRODUCTION), SAMPLES / name)
        ]

    return asyncio.run(collect())


def test_build_check(tmp_path):
    settings = prepare("fastify-pnpm", tmp_path)

    result = run_check(render_containers(settings), "fastify-pnpm")[-1]
    assert result.passed, result.message

    broken = settings.model_copy(update={"start_command": "node missing.js"})
    events = run_check(render_containers(broken), "fastify-pnpm")
    assert events[-1].passed is False
    assert any("missing.js" in (event.log or "") for event in events)
