"""What the API returns."""

from datetime import date

from pydantic import BaseModel, Field

from app.highlight import highlight_lines
from app.images import RUNTIMES, SERVICE_NAMES, Service, Stack
from app.rendering import Files

LOCKFILES = ("uv.lock", "package-lock.json")


class RuntimeChoice(BaseModel):
    version: str
    supported_until: date
    is_supported: bool


class Site(BaseModel):
    """What every page needs to know before it is drawn."""

    name: str
    build_checks: bool = Field(description="Whether this server can build images")
    runtimes: dict[Stack, list[RuntimeChoice]]
    services: dict[Service, str]


class PreviewFile(BaseModel):
    path: str
    content: str
    # One entry per line; each line is a list of (style, text) pairs. Lockfiles
    # are too long to be worth it, so the browser shows them as plain text.
    lines: list[list[tuple[str, str]]] | None


def describe_site(name: str, build_checks: bool) -> Site:
    return Site(
        name=name,
        build_checks=build_checks,
        runtimes={
            stack: [
                RuntimeChoice(
                    version=runtime.version,
                    supported_until=runtime.supported_until,
                    is_supported=runtime.is_supported,
                )
                for runtime in reversed(versions.values())
            ]
            for stack, versions in RUNTIMES.items()
        },
        services=SERVICE_NAMES,
    )


def preview_files(files: Files) -> list[PreviewFile]:
    return [
        PreviewFile(
            path=path,
            content=content,
            lines=None if path in LOCKFILES else highlight_lines(path, content),
        )
        for path, content in sorted(files.items())
    ]
