from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.protection import BodyLimit, SecurityHeaders, reject_other_origins
from app.routes import checks, existing, pages, starter

VERSION = "1.0.0"


class FrontendFiles(StaticFiles):
    """Built files. Those in assets/ have a content hash in their name."""

    def file_response(self, full_path, *args, **kwargs):
        response = super().file_response(full_path, *args, **kwargs)
        hashed = Path(full_path).parent.name == "assets"
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if hashed else "no-cache"
        )
        return response


app = FastAPI(
    title=get_settings().app_name,
    summary="Puts Python and Node.js applications in Docker.",
    version=VERSION,
    # The built-in pages load their scripts from another website.
    docs_url=None,
    redoc_url=None,
    dependencies=[Depends(reject_other_origins)],
)
app.add_middleware(BodyLimit)
app.add_middleware(SecurityHeaders)
app.mount(
    "/static",
    FrontendFiles(directory=get_settings().frontend_path, check_dir=False),
    name="static",
)
for routes in (pages, starter, existing, checks):
    app.include_router(routes.router)


@app.exception_handler(RequestValidationError)
def explain_invalid_request(
    request: Request, error: RequestValidationError
) -> JSONResponse:
    """Name the first problem, without repeating what was sent."""
    problem = error.errors()[0]
    field = next(
        (part for part in reversed(problem["loc"]) if isinstance(part, str)), "body"
    )
    message = problem["msg"].removeprefix("Value error, ")
    return JSONResponse(
        {"detail": message, "field": None if field == "body" else field}, 422
    )


@app.get("/health", tags=["site"])
def health():
    return {"status": "healthy"}


@app.get("/version", tags=["site"])
def version():
    return {"version": VERSION}
