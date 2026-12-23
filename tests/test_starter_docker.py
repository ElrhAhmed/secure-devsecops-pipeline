"""Every kind of new project has to work in Docker from the first command."""

import itertools

import pytest

from app.images import Stack
from app.starter import StarterSpec, render_starter
from tests.containers import running, write_files

pytestmark = pytest.mark.docker

CHOICES = list(itertools.product(Stack, (False, True), (False, True)))
SOURCE = {Stack.PYTHON: "app/main.py", Stack.NODE: "src/app.js"}
TEST = {
    Stack.PYTHON: ["python", "-m", "pytest", "-p", "no:cacheprovider"],
    Stack.NODE: ["npm", "test"],
}


@pytest.fixture(params=CHOICES, ids=lambda c: f"{c[0]}-postgres_{c[1]}-redis_{c[2]}")
def project(request, tmp_path, monkeypatch):
    monkeypatch.setenv("HOST_PORT", "0")
    stack, postgres, redis = request.param
    spec = StarterSpec(
        name="payments-api",
        description='Takes "payments" & more',
        stack=stack,
        postgres=postgres,
        redis=redis,
    )
    write_files(tmp_path, render_starter(spec))
    return spec, tmp_path


def test_development(project):
    spec, folder = project
    with running(folder) as containers:
        assert containers.get(8000, "/") == (200, '{"service":"payments-api"}')
        if spec.postgres or spec.redis:
            assert containers.get(8000, "/ready")[0] == 200

        source = folder / SOURCE[spec.stack]
        source.write_text(source.read_text().replace('"healthy"', '"reloaded"'))
        containers.wait_for(8000, "/health", "reloaded")
        source.write_text(source.read_text().replace('"reloaded"', '"healthy"'))

        containers.run("exec", "app", *TEST[spec.stack])
        assert containers.seconds_to_stop() < 5


def test_production(project):
    spec, folder = project
    with running(folder, "compose.yaml", "compose.production.yaml") as containers:
        assert containers.get(8000, "/health") == (200, '{"status":"healthy"}')
        if spec.postgres or spec.redis:
            assert containers.get(8000, "/ready")[0] == 200
        assert containers.run("exec", "app", "id", "-u") == "1000"
        files = containers.run("exec", "app", "ls", "-a", "/app").split()
        assert not {"tests", "test", "Dockerfile", "uv.lock"} & set(files)
        assert containers.seconds_to_stop() < 5
