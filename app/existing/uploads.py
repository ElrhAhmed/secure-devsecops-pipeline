"""The files that a visitor's browser sends. They are parsed and never executed."""

import re
from pathlib import PurePosixPath
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

MAX_FILES = 200
MAX_CONTENT = 200_000
# Far more than real ones need. Every rule reads them, so size costs time.
MAX_DOCKER_FILE = 40_000

_PATH = re.compile(r"[\w@+~.()\[\] -]+(/[\w@+~.()\[\] -]+){0,9}")
_ENV_EXAMPLES = {".env.example", ".env.sample", ".env.template", ".env.dist"}
_SECRET_NAMES = re.compile(
    r"\.env(\..+)?|\.netrc|\.pgpass|\.htpasswd|id_(rsa|dsa|ecdsa|ed25519)"
    r"|credentials(\..+)?|secrets?\.(json|ya?ml|toml|ini)|.+\.(pem|key|p12|pfx|jks|keystore)",
    re.IGNORECASE,
)
_SECRET_CONTENT = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|^[^#\n]*:_(authToken|password|auth)\s*=",
    re.MULTILINE,
)


def is_secret(path: str) -> bool:
    name = PurePosixPath(path).name
    return name not in _ENV_EXAMPLES and bool(_SECRET_NAMES.fullmatch(name))


def check_path(path: str) -> str:
    if not _PATH.fullmatch(path) or {".", ".."} & set(path.split("/")):
        raise ValueError("Not a relative path inside the project")
    if any(part != part.strip() for part in path.split("/")):
        raise ValueError("Names can't start or end with a space")
    return path


ProjectPath = Annotated[str, Field(max_length=200), AfterValidator(check_path)]


class UploadedFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: ProjectPath
    # Lockfiles are cut after their first lines, which name the format.
    content: str = Field(max_length=MAX_CONTENT)

    @model_validator(mode="after")
    def reject_secrets(self) -> "UploadedFile":
        if is_secret(self.path) or _SECRET_CONTENT.search(self.content):
            raise ValueError(f"{self.path} looks like a secret, so it was refused")
        return self


class DockerFile(UploadedFile):
    content: str = Field(max_length=MAX_DOCKER_FILE)


class ProjectUpload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    folder: str = Field(max_length=255)
    files: list[UploadedFile] = Field(max_length=MAX_FILES)

    @model_validator(mode="after")
    def reject_duplicates(self) -> "ProjectUpload":
        paths = [file.path for file in self.files]
        if len(paths) != len(set(paths)):
            raise ValueError("The same file was sent twice")
        return self


class ProjectFiles:
    """Read access to the uploaded files by path."""

    def __init__(self, upload: ProjectUpload) -> None:
        self.folder = upload.folder
        self._files = {file.path: file.content for file in upload.files}

    def __contains__(self, path: str) -> bool:
        return path in self._files

    def __getitem__(self, path: str) -> str:
        return self._files[path]

    def get(self, path: str) -> str:
        return self._files.get(path, "")

    def matching(self, pattern: str) -> list[str]:
        """Return matching paths, those closest to the project's root first."""
        found = [path for path in self._files if re.fullmatch(pattern, path)]
        return sorted(found, key=lambda path: (path.count("/"), path))

    def line_of(self, path: str, pattern: str) -> int | None:
        """Return the number of the first line that contains the pattern."""
        for number, line in enumerate(self.get(path).splitlines(), start=1):
            if re.search(pattern, line, re.IGNORECASE):
                return number
        return None
