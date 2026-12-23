"""Finds common problems in a Compose file."""

import re
from functools import lru_cache

import yaml

from app.existing.settings import ContainerSettings
from app.review.findings import Problem, Rule

# The health check of each database, by the name of its image.
HEALTH_CHECKS = {
    "postgres": '["CMD", "pg_isready"]',
    "postgis": '["CMD", "pg_isready"]',
    "mysql": '["CMD", "mysqladmin", "ping", "--host", "127.0.0.1"]',
    "mariadb": '["CMD", "healthcheck.sh", "--connect", "--innodb_initialized"]',
    "redis": '["CMD", "redis-cli", "ping"]',
    "valkey": '["CMD", "valkey-cli", "ping"]',
}
DATA_IMAGES = {*HEALTH_CHECKS, "mongo", "elasticsearch", "rabbitmq", "memcached"}
Edit = tuple[tuple[int, int], tuple[int, int], str]


def _children(node: yaml.Node | None) -> dict[str, tuple[yaml.Node, yaml.Node]]:
    """Return the key and value nodes of a mapping by name."""
    if not isinstance(node, yaml.MappingNode):
        return {}
    return {
        key.value: (key, value)
        for key, value in node.value
        if isinstance(key, yaml.ScalarNode)
    }


class ComposeFile:
    """The parsed nodes with their positions. They never become Python objects."""

    def __init__(self, content: str) -> None:
        self.content = content
        try:
            root = yaml.compose(content, Loader=yaml.SafeLoader)
        except (yaml.YAMLError, RecursionError):
            root = None
        self.root = _children(root)
        self.services = {
            name: (key, _children(value))
            for name, (key, value) in _children(
                self.root.get("services", (None, None))[1]
            ).items()
        }

    def image(self, service: str) -> str:
        """Return the image's name without its registry and tag."""
        _, value = self.services[service][1].get("image", (None, None))
        if not isinstance(value, yaml.ScalarNode):
            return ""
        return re.split(r"[:@]", value.value.rpartition("/")[2])[0]

    def replace(self, *edits: Edit) -> str | None:
        """Replace ranges, each given as (line, column) pairs."""
        offsets = [0]
        for line in self.content.splitlines(keepends=True):
            offsets.append(offsets[-1] + len(line))
        text = self.content
        for (line, column), (end_line, end_column), new in sorted(edits, reverse=True):
            start, end = offsets[line] + column, offsets[end_line] + end_column
            text = text[:start] + new + text[end:]
        # An unusual layout can defeat an edit. Offering no fix is better then.
        return text if parse(text).services.keys() == self.services.keys() else None


@lru_cache(maxsize=16)
def parse(content: str) -> ComposeFile:
    """Every rule reads the same text, so it is only parsed once."""
    return ComposeFile(content)


def _start(node: yaml.Node) -> tuple[int, int]:
    return node.start_mark.line, node.start_mark.column


def _end(node: yaml.Node) -> tuple[int, int]:
    return node.end_mark.line, node.end_mark.column


def _items(node: yaml.Node | None) -> list[yaml.ScalarNode]:
    if not isinstance(node, yaml.SequenceNode):
        return []
    return [item for item in node.value if isinstance(item, yaml.ScalarNode)]


def published_database(content: str, settings: ContainerSettings) -> Problem | None:
    compose = parse(content)
    edits: list[Edit] = []
    first = None
    for name, (_, options) in compose.services.items():
        if compose.image(name) not in DATA_IMAGES:
            continue
        for item in _items(options.get("ports", (None, None))[1]):
            if re.fullmatch(r"\d+:\d+(/tcp)?", item.value):
                first = first or (name, item)
                edits.append((_start(item), _end(item), f'"127.0.0.1:{item.value}"'))
    if not first:
        return None
    return Problem(
        title=f"{first[0]} is open to the network",
        why="This port accepts connections from every network that the computer is in, and "
        "Docker bypasses many firewalls. With 127.0.0.1 only your computer can connect. "
        "Other services don't need the port at all.",
        line=first[1].start_mark.line + 1,
        fixed=compose.replace(*edits),
    )


def wide_access(content: str, settings: ContainerSettings) -> Problem | None:
    compose = parse(content)
    for name, (_, options) in compose.services.items():
        key, value = options.get("privileged", (None, None))
        if key and isinstance(value, yaml.ScalarNode) and value.value.lower() == "true":
            return Problem(
                title=f"{name} has full access to the computer",
                why="`privileged` turns off the isolation of the container. Remove it, and "
                "add only the capability that the service needs with `cap_add`.",
                line=key.start_mark.line + 1,
            )
        for item in _items(options.get("volumes", (None, None))[1]):
            if "docker.sock" in item.value:
                return Problem(
                    title=f"{name} controls Docker",
                    why="Whoever controls this service can start a container with access to "
                    "every file on the computer. Remove the docker.sock volume unless the "
                    "service has to manage containers.",
                    line=item.start_mark.line + 1,
                )
    return None


def written_password(content: str, settings: ContainerSettings) -> Problem | None:
    compose = parse(content)
    for _, options in compose.services.values():
        _, environment = options.get("environment", (None, None))
        pairs = [
            (name, value.value, key.start_mark.line)
            for name, (key, value) in _children(environment).items()
            if isinstance(value, yaml.ScalarNode)
        ]
        for item in _items(environment):
            name, _, value = item.value.partition("=")
            pairs.append((name, value, item.start_mark.line))
        for name, value, line in pairs:
            is_secret = re.search(
                r"PASSWORD|SECRET|TOKEN|API_?KEY", name, re.IGNORECASE
            )
            is_choice = re.search(r"RANDOM|ALLOW_EMPTY|_FILE$", name, re.IGNORECASE)
            if is_secret and not is_choice and value and "$" not in value:
                return Problem(
                    title=f"{name[:60]} is written in the file",
                    why="Everyone who can read the repository knows it. That is fine for a "
                    "database that only runs on your computer. For anything else, move it "
                    f"to a .env file and write ${{{name[:60]}}} here.",
                    line=line + 1,
                )
    return None


def early_start(content: str, settings: ContainerSettings) -> Problem | None:
    """Services that need a database should wait until it accepts connections."""
    compose = parse(content)
    databases = {
        name: HEALTH_CHECKS[compose.image(name)]
        for name in compose.services
        if compose.image(name) in HEALTH_CHECKS
    }
    edits: list[Edit] = []
    waited: set[str] = set()
    first = None
    for _, options in compose.services.values():
        key, value = options.get("depends_on", (None, None))
        names = [item.value for item in _items(value)]
        if key is None or not databases.keys() & set(names):
            continue
        first = first or key
        waited |= databases.keys() & set(names)
        indent = " " * (key.start_mark.column + 2)
        lines = [
            f"\n{indent}{name}:\n{indent}  condition: "
            + ("service_healthy" if name in databases else "service_started")
            for name in names
        ]
        last = value.value[-1] if not value.flow_style else value
        edits.append(((_end(key)[0], _end(key)[1] + 1), _end(last), "".join(lines)))
    if first is None:
        return None

    for name in waited:
        _, options = compose.services[name]
        if "healthcheck" in options:
            continue
        key, image = options["image"]
        indent = " " * key.start_mark.column
        check = (
            f"\n{indent}healthcheck:\n{indent}  test: {databases[name]}"
            f"\n{indent}  interval: 5s\n{indent}  timeout: 5s\n{indent}  retries: 20"
        )
        edits.append((_end(image), _end(image), check))
    return Problem(
        title="The application can start before its database is ready",
        why="`depends_on` with only names waits until the database container starts, not "
        "until it accepts connections. A health check makes the application wait.",
        line=first.start_mark.line + 1,
        fixed=compose.replace(*edits),
    )


def lost_data(content: str, settings: ContainerSettings) -> Problem | None:
    compose = parse(content)
    for name, (key, options) in compose.services.items():
        image = compose.image(name)
        if image in {"postgres", "postgis", "mysql", "mariadb", "mongo"} and not (
            {"volumes", "tmpfs", "extends"} & options.keys()
        ):
            return Problem(
                title=f"The data of {name} has no name",
                why="Without a named volume, `docker compose down` leaves the data behind "
                "where the next start doesn't find it. Add one under `volumes`.",
                line=key.start_mark.line + 1,
            )
    return None


def moving_service(content: str, settings: ContainerSettings) -> Problem | None:
    compose = parse(content)
    for _, options in compose.services.values():
        key, value = options.get("image", (None, None))
        if key is None or not isinstance(value, yaml.ScalarNode) or "build" in options:
            continue
        name = value.value
        if "$" in name or "@" in name:
            continue
        tag = name.rpartition("/")[2].partition(":")[2]
        if tag in ("", "latest"):
            return Problem(
                title=f"{name} has no fixed version",
                why="The next pull can bring a new major version, and most databases can't "
                "open data that an older one wrote. Look up the version that runs now with "
                "`docker compose images` and write it here.",
                line=key.start_mark.line + 1,
            )
    return None


def obsolete_version(content: str, settings: ContainerSettings) -> Problem | None:
    compose = parse(content)
    key, value = compose.root.get("version", (None, None))
    if key is None or not isinstance(value, yaml.ScalarNode):
        return None
    lines = content.splitlines(keepends=True)
    line = key.start_mark.line
    end = line + 1
    while end < len(lines) and not lines[end].strip():
        end += 1
    return Problem(
        title="version is no longer used",
        why="Docker Compose ignores it and prints a warning.",
        line=line + 1,
        fixed="".join(lines[:line] + lines[end:]),
    )


RULES: dict[str, Rule] = {
    "wide-access": wide_access,
    "published-database": published_database,
    "written-password": written_password,
    "early-start": early_start,
    "lost-data": lost_data,
    "moving-service": moving_service,
    "obsolete-version": obsolete_version,
}
