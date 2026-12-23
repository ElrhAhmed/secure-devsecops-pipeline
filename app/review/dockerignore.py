"""Checks that secrets and local files stay out of the build."""

from app.existing.settings import ContainerSettings
from app.images import Stack
from app.review.findings import Problem, Rule


def missing_entries(content: str, settings: ContainerSettings) -> Problem | None:
    entries = {
        line.strip().removeprefix("**/").strip("/")
        for line in content.splitlines()
        if line.strip() and not line.startswith("#")
    }
    if entries & {"*", "**"}:
        return None
    wanted = {".git": ".git", ".env": "**/.env", ".env.*": "**/.env.*"}
    if settings.stack is Stack.PYTHON:
        wanted |= {".venv": ".venv", "__pycache__": "**/__pycache__"}
    else:
        wanted |= {"node_modules": "**/node_modules"}
    covered = entries | ({".env", ".env.*"} if ".env*" in entries else set())
    missing = [line for name, line in wanted.items() if name not in covered]
    if not missing:
        return None
    text = content if not content or content.endswith("\n") else content + "\n"
    return Problem(
        title=f"{', '.join(line.removeprefix('**/') for line in missing)} can get into the image",
        why="COPY takes every file that isn't listed here. That can include passwords and "
        "history, and packages that were installed for another system.",
        line=1,
        fixed=text + "\n".join(missing) + "\n",
    )


RULES: dict[str, Rule] = {"missing-ignores": missing_entries}
