from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel

from app.existing.detect import UnknownProject, detect
from app.existing.proposal import ProposalRequest, propose
from app.existing.settings import Detection
from app.existing.uploads import ProjectFiles, ProjectUpload
from app.images import Stack
from app.models import PreviewFile, preview_files
from app.rendering import build_archive
from app.review.findings import Finding

router = APIRouter(prefix="/api/existing", tags=["existing project"])


class DetectionRequest(ProjectUpload):
    stack: Stack | None = None


class Proposal(BaseModel):
    current: list[PreviewFile]
    files: list[PreviewFile]
    findings: list[Finding]


@router.post("/detect")
def detect_project(request: DetectionRequest) -> Detection:
    """Work out how a project runs. The files are parsed and not kept."""
    try:
        return detect(ProjectFiles(request), request.stack)
    except UnknownProject as error:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)
        ) from error


@router.post("/preview")
def preview(request: ProposalRequest) -> Proposal:
    """Return the Docker files for a project, and a review of its own ones."""
    current, files, findings = propose(request)
    return Proposal(
        current=preview_files(current), files=preview_files(files), findings=findings
    )


@router.post("/archive", response_class=Response)
def archive(request: ProposalRequest) -> Response:
    """Return the new and changed files as a zip, to unpack in the project."""
    current, files, _ = propose(request)
    changed = {
        path: content for path, content in files.items() if current.get(path) != content
    }
    name = f"{request.settings.name}-docker"
    return Response(
        build_archive("", changed),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}.zip"'},
    )
