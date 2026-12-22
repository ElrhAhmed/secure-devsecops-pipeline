import json
from html import escape

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import HTMLResponse

from app.config import get_settings
from app.models import Site, describe_site

router = APIRouter()

# The built page has this comment where the server adds what it knows.
SITE_MARKER = "<!--site-->"


@router.get("/api/site", tags=["site"])
def site() -> Site:
    """Return the product name and the versions that can be chosen."""
    settings = get_settings()
    return describe_site(settings.app_name, settings.local_projects is not None)


@router.get("/", include_in_schema=False)
@router.get("/new", include_in_schema=False)
@router.get("/existing", include_in_schema=False)
def page() -> HTMLResponse:
    index = get_settings().frontend_path / "index.html"
    if not index.is_file():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The frontend has not been built. Run `npm run build` in frontend/.",
        )
    data = site()
    # A data block, not a script, so the content policy needs no exception.
    # Escaping "<" keeps a name from closing the element.
    embedded = json.dumps(data.model_dump(mode="json")).replace("<", "\\u003c")
    head = (
        f"<title>{escape(data.name)}</title>"
        f'<script type="application/json" id="site">{embedded}</script>'
    )
    html = index.read_text(encoding="utf-8").replace(SITE_MARKER, head)
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})
