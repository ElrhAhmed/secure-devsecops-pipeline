from fastapi import APIRouter, Response

from app.models import PreviewFile, preview_files
from app.rendering import build_archive
from app.starter import StarterSpec, render_starter

router = APIRouter(prefix="/api/starter", tags=["new project"])


@router.post("/preview")
def preview(spec: StarterSpec) -> list[PreviewFile]:
    """Return the files of a new project."""
    return preview_files(render_starter(spec))


@router.post("/archive", response_class=Response)
def archive(spec: StarterSpec) -> Response:
    """Return the files of a new project as a zip."""
    return Response(
        build_archive(spec.name, render_starter(spec)),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{spec.name}.zip"'},
    )
