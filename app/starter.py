"""Creates a small application that runs in Docker from the first command."""

import json
from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.images import RUNTIMES, SERVICE_IMAGES, Stack
from app.rendering import Files, render

VERSIONS = {Stack.PYTHON: "3.14", Stack.NODE: "26"}
UV_IMAGE = "ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f"

# The lockfiles are stored under this name, which is replaced by the project's.
PLACEHOLDER = "tenon-placeholder"
LOCKS = Path(__file__).parent / "templates" / "starter" / "locks"

NAME_PATTERN = r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$"

_COMMON = {
    "README.md": "starter/README.md.j2",
    ".gitignore": "starter/gitignore.j2",
    ".dockerignore": "starter/dockerignore.j2",
    "compose.yaml": "starter/compose.yaml.j2",
    "compose.production.yaml": "starter/compose.production.yaml.j2",
}
_STACKS = {
    Stack.PYTHON: {
        "Dockerfile": "starter/python/Dockerfile.j2",
        "app/__init__.py": "starter/python/init.py.j2",
        "app/main.py": "starter/python/main.py.j2",
        "pyproject.toml": "starter/python/pyproject.toml.j2",
        "tests/test_main.py": "starter/python/test_main.py.j2",
    },
    Stack.NODE: {
        "Dockerfile": "starter/node/Dockerfile.j2",
        "package.json": "starter/node/package.json.j2",
        "src/app.js": "starter/node/app.js.j2",
        "src/server.js": "starter/node/server.js.j2",
        "test/app.test.js": "starter/node/app.test.js.j2",
    },
}
_POSTGRES = {
    Stack.PYTHON: {"app/database.py": "starter/python/database.py.j2"},
    Stack.NODE: {"src/database.js": "starter/node/database.js.j2"},
}
_REDIS = {
    Stack.PYTHON: {"app/cache.py": "starter/python/cache.py.j2"},
    Stack.NODE: {"src/cache.js": "starter/node/cache.js.j2"},
}
_LOCKFILES = {Stack.PYTHON: "uv.lock", Stack.NODE: "package-lock.json"}


class StarterSpec(BaseModel):
    """The choices that define a new project."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        min_length=3,
        max_length=40,
        pattern=NAME_PATTERN,
        description="Used for the folder and the container image",
        examples=["payments-api"],
    )
    description: str = Field(
        default="",
        max_length=160,
        pattern=r"^[^\x00-\x1f\x7f-\x9f\u2028\u2029\ufeff\ufffe\uffff]*$",
    )
    stack: Stack = Stack.PYTHON
    postgres: bool = False
    redis: bool = False

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def reject_dependency_names(self) -> "StarterSpec":
        if self.name in locked_packages(self.stack):
            raise ValueError(
                f"{self.name} is a package that the project uses. Choose another name."
            )
        return self


def lock_name(stack: Stack, postgres: bool, redis: bool) -> str:
    options = ["postgres"] * postgres + ["redis"] * redis
    return "-".join([stack.value, *options]) + f".{_LOCKFILES[stack]}"


@cache
def _read_lock(name: str) -> str:
    return (LOCKS / name).read_text(encoding="utf-8")


@cache
def locked_packages(stack: Stack) -> frozenset[str]:
    """Every package of the stack. A project can't have the name of one of them."""
    content = _read_lock(lock_name(stack, postgres=True, redis=True))
    if stack is Stack.NODE:
        paths = json.loads(content)["packages"]
        return frozenset(path.rpartition("node_modules/")[2] for path in paths)
    prefix = 'name = "'
    return frozenset(
        line.removeprefix(prefix).rstrip('"')
        for line in content.splitlines()
        if line.startswith(prefix) and PLACEHOLDER not in line
    )


def render_starter(spec: StarterSpec) -> Files:
    """Return the project's files as a mapping of path to content."""
    templates = _COMMON | _STACKS[spec.stack]
    if spec.postgres:
        templates |= _POSTGRES[spec.stack]
    if spec.redis:
        templates |= _REDIS[spec.stack]

    runtime = RUNTIMES[spec.stack][VERSIONS[spec.stack]]
    context = {
        "name": spec.name,
        "description": spec.description,
        "stack": spec.stack.value,
        "postgres": spec.postgres,
        "redis": spec.redis,
        "runtime": runtime,
        "uv_image": UV_IMAGE,
        "service_images": SERVICE_IMAGES,
    }
    files = {path: render(name, **context) for path, name in templates.items()}
    lock = _read_lock(lock_name(spec.stack, spec.postgres, spec.redis))
    files[_LOCKFILES[spec.stack]] = lock.replace(PLACEHOLDER, spec.name)
    return dict(sorted(files.items()))
