import ast
import io
import itertools
import json
import re
import tomllib
import zipfile

import pytest
import yaml
from pydantic import ValidationError

from app.highlight import highlight_lines
from app.images import Stack
from app.starter import PLACEHOLDER, StarterSpec, render_starter

AWKWARD_TEXT = """Says "hi" & <b>it's</b> 100% {{ fine }} [[ really ]] ${HOME} \\n é"""
EVERY_SPEC = [
    StarterSpec(
        name="demo-api",
        description=AWKWARD_TEXT,
        stack=stack,
        postgres=postgres,
        redis=redis,
    )
    for stack, postgres, redis in itertools.product(Stack, (False, True), (False, True))
]


class ComposeLoader(yaml.SafeLoader):
    """Knows the !reset tag of Compose."""


ComposeLoader.add_constructor("!reset", lambda loader, node: None)


@pytest.fixture(
    params=EVERY_SPEC, ids=lambda s: f"{s.stack}-postgres_{s.postgres}-redis_{s.redis}"
)
def spec(request) -> StarterSpec:
    return request.param


def test_generated_files_are_valid(spec):
    for path, content in render_starter(spec).items():
        assert PLACEHOLDER not in content
        assert "\n\n\n\n" not in content
        if path.endswith(".py"):
            ast.parse(content)
        elif path.endswith(".json"):
            json.loads(content)
        elif path.endswith((".toml", "uv.lock")):
            tomllib.loads(content)
        elif path.endswith(".yaml"):
            yaml.load(content, ComposeLoader)


def test_description_survives_quoting(spec):
    files = render_starter(spec)

    if spec.stack is Stack.NODE:
        found = json.loads(files["package.json"])["description"]
    else:
        found = tomllib.loads(files["pyproject.toml"])["project"]["description"]
    assert found == AWKWARD_TEXT


def test_dependencies_match_the_lockfile(spec):
    files = render_starter(spec)

    if spec.stack is Stack.NODE:
        lock = json.loads(files["package-lock.json"])
        wanted = json.loads(files["package.json"])["dependencies"]
        assert lock["packages"][""]["dependencies"] == wanted
        assert lock["name"] == "demo-api"
    else:
        lock = tomllib.loads(files["uv.lock"])
        locked = {package["name"]: package["version"] for package in lock["package"]}
        for requirement in tomllib.loads(files["pyproject.toml"])["project"][
            "dependencies"
        ]:
            name, version = re.sub(r"\[.*\]", "", requirement).split("==")
            assert locked[name] == version


def test_every_image_is_pinned_by_digest(spec):
    files = render_starter(spec)
    images = re.findall(r"^FROM (\S+[:@]\S+)", files["Dockerfile"], re.MULTILINE)
    images += re.findall(r"^    image: (\S+)", files["compose.yaml"], re.MULTILINE)

    assert len(images) >= 1 + spec.postgres + spec.redis
    for image in images:
        assert re.search(r":\d[\w.-]*@sha256:[0-9a-f]{64}$", image), image


def test_services_are_health_checked_and_keep_their_data(spec):
    services = yaml.safe_load(render_starter(spec)["compose.yaml"])["services"]

    for name in services.keys() - {"app"}:
        assert services[name]["healthcheck"]["test"]
        assert services[name]["volumes"]
        assert "ports" not in services[name]
        assert services["app"]["depends_on"][name] == {"condition": "service_healthy"}


def test_secrets_stay_out_of_git_and_the_image(spec):
    files = render_starter(spec)

    assert ".env" in files[".dockerignore"].splitlines()
    assert ".env" in files[".gitignore"].splitlines()


@pytest.mark.parametrize(
    "name", ["ab", "1-api", "Api", "a--b", "api-", "../etc", "a b", "x" * 41]
)
def test_unusable_names_are_refused(name):
    with pytest.raises(ValidationError):
        StarterSpec(name=name)


@pytest.mark.parametrize(("stack", "name"), [("python", "redis"), ("node", "express")])
def test_names_of_dependencies_are_refused(stack, name):
    with pytest.raises(ValidationError, match="Choose another name"):
        StarterSpec(name=name, stack=stack)


def test_archive_contains_the_files_and_is_repeatable(client, spec):
    def download():
        body = spec.model_dump(mode="json")
        return client.post("/api/starter/archive", json=body)

    response = download()

    assert (
        response.headers["content-disposition"] == 'attachment; filename="demo-api.zip"'
    )
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        contents = {name: archive.read(name).decode() for name in archive.namelist()}
    expected = render_starter(spec)
    assert contents == {f"demo-api/{path}": text for path, text in expected.items()}
    assert download().content == response.content


def test_highlighting_preserves_the_source(spec):
    for path, content in render_starter(spec).items():
        lines = highlight_lines(path, content)
        rebuilt = "\n".join("".join(text for _, text in line) for line in lines)

        assert rebuilt == content.removesuffix("\n")


def test_preview_leaves_lockfiles_plain(client):
    files = client.post("/api/starter/preview", json={"name": "demo-api"}).json()
    lines = {file["path"]: file["lines"] for file in files}

    assert lines["uv.lock"] is None
    assert lines["Dockerfile"]
