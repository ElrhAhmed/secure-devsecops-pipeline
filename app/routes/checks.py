from collections.abc import AsyncIterator
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict

from app.checks import CheckError, Event, check_project, find_project, running
from app.config import get_settings
from app.existing.containerize import render_containers
from app.existing.proposal import ProposalRequest, propose
from app.existing.uploads import ProjectPath
from app.starter import StarterSpec, render_starter

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def allow_local_requests(request: Request) -> None:
    """Refuse other websites, also those whose name points to this computer."""
    if get_settings().local_projects is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "This server does not build images."
        )
    host = urlsplit(f"//{request.headers.get('host', '')}").hostname
    if host not in LOCAL_HOSTS or "origin" not in request.headers:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Open this page through localhost to build."
        )
    if running.locked():
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Another check is running. Wait for it to end."
        )


router = APIRouter(
    prefix="/api/checks",
    tags=["build check"],
    dependencies=[Depends(allow_local_requests)],
)


class ExistingCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # The project's folder, relative to LOCAL_PROJECTS.
    folder: ProjectPath
    proposal: ProposalRequest


def _stream(events: AsyncIterator[Event]) -> StreamingResponse:
    async def lines() -> AsyncIterator[str]:
        async for event in events:
            yield event.model_dump_json(exclude_none=True) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson")


@router.post("/starter")
def check_starter(spec: StarterSpec) -> StreamingResponse:
    """Build and start a new project. Returns one JSON event per line."""
    files = render_starter(spec)
    return _stream(check_project(files, ["compose.yaml", "compose.production.yaml"]))


@router.post("/existing")
def check_existing(request: ExistingCheck) -> StreamingResponse:
    """Build and start a copy of a project with the proposed files."""
    root: Path = get_settings().local_projects
    try:
        source = find_project(root, request.folder)
    except CheckError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error

    _, files, _ = propose(request.proposal)
    # The project's own Compose file can reach outside the project, so the check
    # always uses a generated one.
    own_dockerfile = "compose.production.yaml" not in files and any(
        file.path.lower() == "dockerfile" for file in request.proposal.docker_files
    )
    containers = render_containers(request.proposal.settings, own_dockerfile)
    compose_files = {
        f"tenon-{path}": content
        for path, content in containers.items()
        if path.startswith("compose.")
    }
    return _stream(check_project(files | compose_files, sorted(compose_files), source))
