"""Reads the sample projects the way the browser does."""

from pathlib import Path

from app.existing.detect import detect
from app.existing.settings import ContainerSettings, Detection
from app.existing.uploads import ProjectFiles, ProjectUpload

SAMPLES = Path(__file__).parent / "samples"
LOCKFILES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "uv.lock",
    "Pipfile.lock",
}


def upload(folder: str, files: dict[str, str]) -> ProjectUpload:
    listed = [{"path": path, "content": content} for path, content in files.items()]
    return ProjectUpload(folder=folder, files=listed)


def read_sample(name: str) -> dict[str, str]:
    folder = SAMPLES / name
    files = {}
    for path in sorted(folder.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            content = path.read_text(encoding="utf-8")
            if path.name in LOCKFILES:
                content = content[:1000]
            files[path.relative_to(folder).as_posix()] = content
    return files


def detect_files(files: dict[str, str], folder: str = "sample") -> Detection:
    return detect(ProjectFiles(upload(folder, files)))


def confirm(detection: Detection, **answers: object) -> ContainerSettings:
    """Accept the detected settings, with answers to the open questions."""
    known = {k: v for k, v in detection.settings.items() if v is not None}
    return ContainerSettings.model_validate(known | answers)
