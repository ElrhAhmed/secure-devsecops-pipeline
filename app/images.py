"""The pinned base images. scripts/update_images.py refreshes them."""

import json
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path

_CATALOGUE = json.loads(
    (Path(__file__).parent / "data" / "images.json").read_text(encoding="utf-8")
)


class Stack(StrEnum):
    PYTHON = "python"
    NODE = "node"


class Service(StrEnum):
    POSTGRES = "postgres"
    MYSQL = "mysql"
    REDIS = "redis"


STACK_NAMES = {Stack.PYTHON: "Python", Stack.NODE: "Node.js"}
SERVICE_NAMES = {
    Service.POSTGRES: "PostgreSQL",
    Service.MYSQL: "MySQL",
    Service.REDIS: "Redis",
}


@dataclass(frozen=True)
class Runtime:
    stack: Stack
    version: str
    exact_version: str
    suite: str
    supported_until: date
    variants: dict[str, str]

    @property
    def image(self) -> str:
        return self.variants["slim"]

    @property
    def is_supported(self) -> bool:
        return date.today() <= self.supported_until


def _reference(pin: dict[str, str]) -> str:
    return f"{pin['image']}@{pin['digest']}"


def _load_runtime(stack: Stack, version: str, data: dict) -> Runtime:
    tag = data["variants"]["slim"]["image"].partition(":")[2]
    return Runtime(
        stack=stack,
        version=version,
        exact_version=tag.partition("-")[0],
        suite=data["suite"],
        supported_until=date.fromisoformat(data["supported_until"]),
        variants={name: _reference(pin) for name, pin in data["variants"].items()},
    )


# Oldest version first.
RUNTIMES = {
    stack: {
        version: _load_runtime(stack, version, data)
        for version, data in _CATALOGUE["runtimes"][stack].items()
    }
    for stack in Stack
}
SERVICE_IMAGES = {
    service: _reference(_CATALOGUE["services"][service]) for service in Service
}
NGINX_IMAGE = _reference(_CATALOGUE["services"]["nginx"])
