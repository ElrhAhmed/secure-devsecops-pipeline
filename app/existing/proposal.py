"""Combines the generated Docker files with those that the project already has."""

import re
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.existing.containerize import render_containers
from app.existing.evidence import COMPOSE, DOCKERFILE
from app.existing.settings import ContainerSettings
from app.existing.uploads import DockerFile
from app.rendering import Files
from app.review import compose, dockerfile, dockerignore
from app.review.findings import Finding, apply_rules

REVIEWS = {
    DOCKERFILE: dockerfile.RULES,
    COMPOSE: compose.RULES,
    r"\.dockerignore": dockerignore.RULES,
}


class Mode(StrEnum):
    FIX = "fix"
    REPLACE = "replace"


class ProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    settings: ContainerSettings
    docker_files: list[DockerFile] = Field(default=[], max_length=6)
    mode: Mode = Mode.FIX
    declined: list[str] = Field(default=[], max_length=50)


def propose(request: ProposalRequest) -> tuple[Files, Files, list[Finding]]:
    """Return the current files, the proposed ones and what the review found."""
    current: Files = {}
    fixed: Files = {}
    findings: list[Finding] = []
    for pattern, rules in REVIEWS.items():
        file = next(
            (f for f in request.docker_files if re.fullmatch(pattern, f.path)), None
        )
        if file is None:
            continue
        # Windows line endings would show every line as changed.
        content = file.content.replace("\r\n", "\n")
        current[file.path] = content
        fixed[file.path], found = apply_rules(
            file.path, content, rules, request.settings, set(request.declined)
        )
        findings += found

    def existing(pattern: str) -> str | None:
        return next((path for path in current if re.fullmatch(pattern, path)), None)

    own_dockerfile = existing(DOCKERFILE)
    own_compose = existing(COMPOSE)
    keep = request.mode is Mode.FIX
    generated = render_containers(
        request.settings,
        own_dockerfile=keep and own_dockerfile is not None,
        compose_file=own_compose or "compose.yaml",
    )
    if own_dockerfile and "Dockerfile" in generated:
        generated[own_dockerfile] = generated.pop("Dockerfile")
    if not keep:
        return current, generated, findings
    if own_compose:
        # It refers to stages that only the generated Compose file knows.
        generated.pop("compose.production.yaml", None)
    return current, generated | fixed, findings
