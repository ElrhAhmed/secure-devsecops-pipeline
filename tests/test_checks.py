import asyncio

import pytest

from app import checks
from app.checks import CheckError, find_project
from app.config import get_settings

ORIGIN = {"Origin": "http://localhost:8000"}
SPEC = {"name": "demo-api"}


@pytest.fixture
def projects(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_PROJECTS", str(tmp_path))
    get_settings.cache_clear()
    return tmp_path


def test_checks_are_off_by_default(client):
    assert (
        client.post("/api/checks/starter", json=SPEC, headers=ORIGIN).status_code == 404
    )
    assert client.get("/api/site").json()["build_checks"] is False


def test_only_this_computer_can_start_a_check(client, projects):
    def status(**headers):
        return client.post(
            "/api/checks/starter", json=SPEC, headers=headers
        ).status_code

    assert status() == 403
    # Another name for this computer, as in a DNS rebinding attack.
    assert status(Host="evil.example:8000", Origin="http://evil.example:8000") == 403


def test_projects_outside_the_folder_are_refused(projects, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside")
    (projects / "link").symlink_to(outside)
    (projects / "inside").mkdir()

    assert find_project(projects, "inside") == projects / "inside"
    for path in ("link", "..", "missing"):
        with pytest.raises(CheckError):
            find_project(projects, path)


def test_the_copy_leaves_secrets_and_links_alone(tmp_path):
    source, target = tmp_path / "source", tmp_path / "target"
    (source / "node_modules").mkdir(parents=True)
    (source / ".env").write_text("SECRET=1")
    (source / "app.js").write_text("")
    victim = tmp_path / "victim"
    victim.write_text("untouched")
    (source / "Dockerfile").symlink_to(victim)
    target.mkdir()

    checks._prepare(target, source, {"Dockerfile": "FROM x"})

    names = {path.name for path in target.iterdir()}
    assert names == {"app.js", "Dockerfile", "tenon-check.yaml"}
    assert (target / "Dockerfile").read_text() == "FROM x"
    assert victim.read_text() == "untouched"


def test_a_missing_docker_is_reported(monkeypatch):
    monkeypatch.setenv("PATH", "/nowhere")

    async def collect():
        return [event async for event in checks.check_project({}, [])]

    events = asyncio.run(collect())

    assert events[-1].passed is False
    assert "not installed" in events[-1].message
