"""What has to be known about a project to put it in Docker."""

from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from app.existing.uploads import ProjectPath
from app.images import RUNTIMES, Service, Stack
from app.starter import NAME_PATTERN


class PackageManager(StrEnum):
    PIP = "pip"
    POETRY = "poetry"
    UV = "uv"
    PIPENV = "pipenv"
    NPM = "npm"
    YARN = "yarn"
    PNPM = "pnpm"


MANAGERS = {
    Stack.PYTHON: ["pip", "poetry", "uv", "pipenv"],
    Stack.NODE: ["npm", "yarn", "pnpm"],
}


def _check_command(value: str) -> str:
    value = value.strip()
    if not value.isprintable():
        raise ValueError("Enter the command on one line")
    # In a Dockerfile these would make the next lines part of the command.
    if value.endswith("\\") or "<<" in value:
        raise ValueError("Commands can't end with a backslash or contain <<")
    return value


Command = Annotated[str, Field(max_length=400), AfterValidator(_check_command)]
SystemPackage = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9+.-]{1,60}$")]
Variable = Annotated[str, Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,80}$")]
ToolVersion = Annotated[str, Field(pattern=r"^[0-9]+(\.[0-9]+){0,2}$")]


class ContainerSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=60, pattern=NAME_PATTERN)
    stack: Stack
    version: str
    package_manager: PackageManager
    # Manifests, lockfiles and the files that they refer to.
    install_files: list[ProjectPath] = Field(max_length=60)
    # Version of the package manager, when the project asks for one.
    manager_version: ToolVersion | None = None
    # Some installs need the whole project, such as npm workspaces.
    install_needs_source: bool = False
    build_command: Command = ""
    start_command: Command
    dev_command: Command = ""
    # Set for a frontend whose build is only files, which nginx then serves.
    static_folder: ProjectPath | None = None
    port: int | None = Field(default=None, ge=1024, le=65535)
    health_path: str | None = Field(
        default=None, max_length=120, pattern=r"^/[A-Za-z0-9/_.-]*$"
    )
    build_packages: list[SystemPackage] = Field(default=[], max_length=40)
    runtime_packages: list[SystemPackage] = Field(default=[], max_length=40)
    writable_folders: list[ProjectPath] = Field(default=[], max_length=10)
    services: list[Service] = []
    variables: list[Variable] = Field(default=[], max_length=200)

    @model_validator(mode="after")
    def check_combination(self) -> "ContainerSettings":
        if self.version not in RUNTIMES[self.stack]:
            raise ValueError(f"Choose one of the listed versions, not {self.version}")
        if self.package_manager not in MANAGERS[self.stack]:
            raise ValueError("The package manager belongs to another language")
        if self.static_folder and not (self.build_command and self.port):
            raise ValueError("A static site needs a build command and a port")
        if not self.static_folder and not self.start_command:
            raise ValueError("Enter the command that starts the application")
        return self

    @property
    def lockfile(self) -> str | None:
        """The lockfile of the chosen package manager, if the project has it."""
        names = {
            PackageManager.POETRY: ["poetry.lock"],
            PackageManager.UV: ["uv.lock"],
            PackageManager.PIPENV: ["Pipfile.lock"],
            PackageManager.NPM: ["package-lock.json", "npm-shrinkwrap.json"],
            PackageManager.YARN: ["yarn.lock"],
            PackageManager.PNPM: ["pnpm-lock.yaml"],
        }.get(self.package_manager, [])
        return next((name for name in names if name in self.install_files), None)


class Status(StrEnum):
    FOUND = "found"  # A file states it.
    CHECK = "check"  # The best reading, which the visitor has to confirm.
    MISSING = "missing"  # Nothing says it, so the visitor has to enter it.


class Evidence(BaseModel):
    status: Status
    file: str | None = None
    line: int | None = None
    note: str = ""


class Notice(BaseModel):
    title: str
    text: str
    is_warning: bool = True


class Detection(BaseModel):
    # The fields of ContainerSettings. Those without an answer are None.
    settings: dict[str, object]
    evidence: dict[str, Evidence]
    notices: list[Notice]
