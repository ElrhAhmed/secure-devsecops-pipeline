"""Works out how an existing project runs, from its files alone."""

from app.existing.evidence import Findings, detect_variables, slug
from app.existing.node import detect_node
from app.existing.python import detect_python
from app.existing.settings import Detection, Evidence, Notice, Status
from app.existing.uploads import ProjectFiles
from app.images import RUNTIMES, STACK_NAMES, Stack

PYTHON_FILES = r"requirements.*\.txt|requirements/.+\.txt|pyproject\.toml|Pipfile|setup\.py|manage\.py"


class UnknownProject(Exception):
    """The files don't belong to a supported stack."""


def detect(files: ProjectFiles, stack: Stack | None = None) -> Detection:
    python = files.matching(PYTHON_FILES) or files.matching(r"[^/]+\.py")
    node = "package.json" in files
    if not python and not node:
        raise UnknownProject(
            "No Python or Node.js project was found in this folder. Choose the folder "
            "that contains requirements.txt, pyproject.toml or package.json."
        )
    chosen = stack or (Stack.PYTHON if python else Stack.NODE)
    findings = detect_python(files) if chosen is Stack.PYTHON else detect_node(files)

    if python and node:
        findings.evidence["stack"] = Evidence(
            status=Status.CHECK,
            file=python[0],
            note=f"The folder has both {python[0]} and package.json. Choose the one "
            "that runs in this container.",
        )
    else:
        findings.evidence["stack"].file = python[0] if python else "package.json"

    findings.found("name", slug(files.folder), note="From the folder's name")
    findings.settings["writable_folders"] = []
    detect_variables(findings)
    _warn_about_support(findings)
    return findings.result()


def _warn_about_support(findings: Findings) -> None:
    version = findings.settings.get("version")
    if version is None:
        return
    runtime = RUNTIMES[findings.stack][version]
    if not runtime.is_supported:
        name = STACK_NAMES[findings.stack]
        notice = Notice(
            title=f"{name} {version} no longer gets security fixes",
            text=f"Its support ended in {runtime.supported_until:%B %Y}. The container "
            "uses it because the application needs it. Plan an upgrade, and don't "
            "expose the application to the internet without protection in front of it.",
        )
        findings.notices.insert(0, notice)
