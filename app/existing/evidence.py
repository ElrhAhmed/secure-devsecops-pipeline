"""Collects the answers of a detection, with the file that each one came from."""

import re
import tomllib
from typing import Any

from app.existing.settings import Detection, Evidence, Notice, Status
from app.existing.uploads import ProjectFiles
from app.existing.versions import runtime_for
from app.images import SERVICE_NAMES, STACK_NAMES, Service, Stack

DOCKERFILE = r"Dockerfile|dockerfile"
COMPOSE = r"(docker-)?compose\.ya?ml"

# Paths that name a health check in a route definition.
_HEALTH = (
    r"""["'](/(?:api/)?(?:healthz?|healthcheck|health-check|livez|ping|status)/?)["']"""
)
_LOCAL_ONLY = r"""["'](?:127\.0\.0\.1|localhost)["']"""


class Findings:
    def __init__(self, files: ProjectFiles, stack: Stack) -> None:
        self.files = files
        self.stack = stack
        self.settings: dict[str, Any] = {}
        self.evidence: dict[str, Evidence] = {}
        self.notices: list[Notice] = []
        self.found("stack", stack.value)

    def _record(self, field: str, value: Any, **details: Any) -> None:
        self.settings[field] = value
        self.evidence[field] = Evidence(**details)

    def found(
        self,
        field: str,
        value: Any,
        file: str | None = None,
        line: int | None = None,
        note: str = "",
    ) -> None:
        self._record(field, value, status=Status.FOUND, file=file, line=line, note=note)

    def check(
        self,
        field: str,
        value: Any,
        note: str,
        file: str | None = None,
        line: int | None = None,
    ) -> None:
        self._record(field, value, status=Status.CHECK, file=file, line=line, note=note)

    def missing(self, field: str, note: str) -> None:
        self._record(field, None, status=Status.MISSING, note=note)

    def warn(self, title: str, text: str) -> None:
        self.notices.append(Notice(title=title, text=text))

    def result(self) -> Detection:
        return Detection(
            settings=self.settings, evidence=self.evidence, notices=self.notices
        )


def slug(folder: str) -> str:
    name = re.sub(r"[^a-z0-9]+", "-", folder.lower()).strip("-0123456789")
    return name[:60].rstrip("-") if len(name) > 1 else "my-app"


# Keys with this many parts take very long to parse, and no real file has them.
_DEEP_KEY = re.compile(r"""(?<![\w"'-])(?:[\w"'-]+\s*\.\s*){40}""")


def read_toml(files: ProjectFiles, path: str) -> dict[str, Any]:
    if _DEEP_KEY.search(files.get(path)):
        return {}
    try:
        return tomllib.loads(files.get(path))
    except (tomllib.TOMLDecodeError, RecursionError):
        return {}


def table(data: Any, *keys: str) -> dict[str, Any]:
    """Return a nested table, or an empty one if any part has another type."""
    for key in keys:
        data = data.get(key) if isinstance(data, dict) else None
    return data if isinstance(data, dict) else {}


def detect_version(
    findings: Findings, declarations: list[tuple[str, int | None, str]]
) -> None:
    """Use the first declaration: a file, a line and the version it asks for."""
    name = STACK_NAMES[findings.stack]
    for file, line, declared in declarations:
        runtime, is_exact = runtime_for(findings.stack, declared)
        if runtime is None:
            findings.missing(
                "version",
                f"{file} asks for {name} {declared[:40]}, which has no image here. "
                "Choose the closest version and test the application with it.",
            )
        elif is_exact:
            findings.found("version", runtime.version, file, line)
        else:
            findings.check(
                "version",
                runtime.version,
                f"{file} allows {declared[:40]}. This is the newest supported version "
                "in that range. Choose the one that the application runs on today.",
                file,
                line,
            )
        break
    else:
        command = "python --version" if findings.stack is Stack.PYTHON else "node -v"
        findings.missing(
            "version",
            f"No file names a {name} version. Run `{command}` where the application "
            "works today.",
        )


def dockerfile_instruction(files: ProjectFiles, name: str) -> tuple[str, int, str]:
    """Return the file, line and value of the last such instruction."""
    result = ("", 0, "")
    for path in files.matching(DOCKERFILE)[:1]:
        for number, line in enumerate(files[path].splitlines(), start=1):
            match = re.match(rf"\s*{name}\s+(.+)", line, re.IGNORECASE)
            if match:
                result = (path, number, match[1].strip())
    return result


def dockerfile_version(files: ProjectFiles, image: str) -> list[tuple[str, int, str]]:
    for path in files.matching(DOCKERFILE)[:1]:
        for number, line in enumerate(files[path].splitlines(), start=1):
            match = re.match(
                rf"\s*FROM\s+(?:--\S+\s+)?(?:\S+/)?{image}:(\d[\d.]*)",
                line,
                re.IGNORECASE,
            )
            if match:
                return [(path, number, match[1])]
    return []


def procfile_command(findings: Findings) -> tuple[str, int] | None:
    others = []
    web = None
    for number, line in enumerate(findings.files.get("Procfile").splitlines(), 1):
        match = re.match(r"([\w-]+):\s*(.+)", line)
        if match and match[1] == "web":
            web = (match[2].strip(), number)
        elif match:
            others.append(match[1])
    if others:
        findings.warn(
            "Only the web process is set up",
            f"Procfile also starts {', '.join(others[:5])}. Run each of them as another "
            "service with the same image and its own command.",
        )
    return web


def port_in(command: str) -> int | None:
    match = re.search(
        r"(?:--port[= ]|-p[= ]?|--bind[= ]\S*?:|-b[= ]?\S*?:|:)(\d{4,5})\b", command
    )
    return int(match[1]) if match and 1024 <= int(match[1]) <= 65535 else None


def search_sources(
    files: ProjectFiles, paths: list[str], pattern: str
) -> tuple[str, int, str] | None:
    """Return the file, line and first group of the first match."""
    for path in paths:
        for number, line in enumerate(files[path].splitlines(), start=1):
            match = re.search(pattern, line[:2000])
            if match:
                return path, number, match[1] if match.lastindex else match[0]
    return None


def detect_health(findings: Findings, sources: list[str]) -> None:
    match = search_sources(findings.files, sources, _HEALTH)
    if match:
        file, line, path = match
        findings.found("health_path", path, file, line)
    else:
        findings.check(
            "health_path",
            None,
            "No health address was found, so the check only confirms that the port "
            "accepts connections. Enter a path that answers without signing in.",
        )


def warn_about_local_address(findings: Findings, sources: list[str]) -> None:
    match = search_sources(
        findings.files, sources, rf"(?:listen|\brun)\(.*{_LOCAL_ONLY}"
    )
    if match:
        file, line, _ = match
        findings.warn(
            "The application only accepts local connections",
            f"{file} line {line} listens on localhost, which can't be reached from "
            "outside a container. Listen on 0.0.0.0 instead.",
        )


def detect_services(
    findings: Findings,
    dependencies: dict[str, tuple[str, int | None]],
    clients: dict[Service, set[str]],
) -> None:
    """Find services from client libraries, and from an existing Compose file."""
    services: dict[Service, tuple[str, int | None, str]] = {}
    for service, names in clients.items():
        for name in sorted(names & dependencies.keys()):
            file, line = dependencies[name]
            services.setdefault(service, (file, line, name))

    others = {
        "MongoDB": {"pymongo", "motor", "mongoengine", "mongoose", "mongodb"},
        "RabbitMQ": {"pika", "aio-pika", "amqplib"},
        "Elasticsearch": {"elasticsearch", "@elastic/elasticsearch"},
        "Kafka": {"kafka-python", "confluent-kafka", "aiokafka", "kafkajs"},
    }
    for path in findings.files.matching(COMPOSE)[:1]:
        for number, line in enumerate(findings.files[path].splitlines(), start=1):
            match = re.match(r"\s*image:\s*[\"']?(?:\S+/)?([a-z]+)", line)
            image = {"mariadb": "mysql", "postgis": "postgres"}.get(
                match[1] if match else "", match[1] if match else ""
            )
            if image in set(Service):
                services.setdefault(Service(image), (path, number, match[1]))

    unsupported = [
        name for name, libraries in others.items() if libraries & dependencies.keys()
    ]
    if unsupported:
        findings.warn(
            f"{' and '.join(unsupported)} must be added by hand",
            "The project has a client library for it, but only these are set up: "
            f"{', '.join(SERVICE_NAMES.values())}.",
        )

    chosen = [service for service in Service if service in services]
    if not chosen:
        findings.found("services", [], note="No client library was found")
        return
    file, line, _ = services[chosen[0]]
    note = "; ".join(
        f"{SERVICE_NAMES[service]}: {services[service][2]} in {services[service][0]}"
        for service in chosen
    )
    findings.found("services", chosen, file, line, note)


def detect_variables(findings: Findings) -> None:
    for path in findings.files.matching(r"\.env\.(example|sample|template|dist)"):
        names = re.findall(
            r"^\s*(?:export\s+)?([A-Za-z_]\w{0,80})\s*=",
            findings.files[path],
            re.MULTILINE,
        )
        findings.settings["variables"] = list(dict.fromkeys(names))[:200]
        return
    findings.settings["variables"] = []
