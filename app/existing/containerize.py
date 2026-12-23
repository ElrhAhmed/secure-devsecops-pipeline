"""Writes the Docker files of an existing project."""

import re

from app.existing.commands import (
    exec_form,
    handles_signals,
    health_command,
    with_port,
)
from app.existing.settings import ContainerSettings, PackageManager
from app.images import NGINX_IMAGE, RUNTIMES, SERVICE_IMAGES, Service, Stack
from app.rendering import Files, render
from app.starter import UV_IMAGE

# The last releases that run on each Python version. Others use the newest.
POETRY = {
    "2.7": "1.1.15",
    "3.6": "1.1.15",
    "3.7": "1.5.1",
    "3.8": "1.8.5",
    "3.9": "2.2.1",
}
PIPENV = {
    "2.7": "2021.5.29",
    "3.6": "2022.4.8",
    "3.7": "2023.10.3",
    "3.8": "2024.4.1",
    "3.9": "2025.0.4",
    "3.10": "2026.10.4",
}
NEWEST_POETRY = "2.5.3"
NEWEST_PIPENV = "2026.14.4"
VIRTUALENV = "20.15.1"
YARN_CLASSIC = "1.22.22"

_HOST = r"(?:HOST|HOSTNAME|SERVER)"
_USER = r"(?:USER|USERNAME)"
_PASSWORD = r"(?:PASSWORD|PASS)"  # nosec B105
_NAME = r"(?:NAME|DATABASE|DB|DBNAME)"


def render_containers(
    settings: ContainerSettings,
    own_dockerfile: bool = False,
    compose_file: str = "compose.yaml",
) -> Files:
    """Return the Docker files. The Compose file can also use an own Dockerfile."""
    context = _context(settings) | {
        "own_dockerfile": own_dockerfile,
        "compose_file": compose_file,
    }
    files = {
        ".dockerignore": render("existing/dockerignore.j2", **context),
        compose_file: render("existing/compose.yaml.j2", **context),
    }
    if not own_dockerfile:
        files["Dockerfile"] = render(
            f"existing/{settings.stack}.Dockerfile.j2", **context
        )
        files["compose.production.yaml"] = render(
            "existing/compose.production.yaml.j2", **context
        )
        if settings.static_folder:
            files["nginx.conf"] = render("existing/nginx.conf.j2", **context)
    return files


def _context(settings: ContainerSettings) -> dict[str, object]:
    port = settings.port
    is_python = settings.stack is Stack.PYTHON
    start = exec_form(settings.start_command, port) if settings.start_command else []
    development = (
        exec_form(settings.dev_command, port) if settings.dev_command else start
    )
    use_init = not handles_signals(start)
    health = None
    if port and not settings.static_folder:
        health = health_command(is_python, settings.version, port, settings.health_path)
    return {
        "name": settings.name,
        "stack": settings.stack.value,
        "runtime": RUNTIMES[settings.stack][settings.version],
        "images": {"uv": UV_IMAGE, "nginx": NGINX_IMAGE},
        "service_images": SERVICE_IMAGES,
        "manager": settings.package_manager.value,
        "install": (_python_install if is_python else _node_install)(settings),
        "copies": copy_instructions(_install_files(settings)),
        "needs_source": settings.install_needs_source,
        "build_command": with_port(settings.build_command, port),
        "start_command": start,
        "dev_command": development or ["npm", "start"],
        "static_folder": settings.static_folder,
        "port": port,
        "health_command": health,
        "health_path": settings.health_path or "/",
        "build_packages": settings.build_packages,
        "runtime_packages": [
            *settings.runtime_packages,
            *(["tini"] if use_init else []),
        ],
        "use_init": use_init,
        "writable_folders": settings.writable_folders,
        "services": [
            service.value for service in Service if service in settings.services
        ],
        "environment": service_environment(settings.services, settings.variables),
    }


def _install_files(settings: ContainerSettings) -> list[str]:
    """Leave out the files that belong to another package manager."""
    if settings.stack is Stack.PYTHON:
        return settings.install_files
    used = {
        PackageManager.NPM: {".npmrc"},
        PackageManager.YARN: {".yarnrc.yml", ".yarnrc"},
        PackageManager.PNPM: {".npmrc", "pnpm-workspace.yaml"},
    }[settings.package_manager]
    used |= {"package.json", settings.lockfile}
    return [path for path in settings.install_files if path in used]


def copy_instructions(paths: list[str]) -> list[str]:
    """Group the files by folder, because COPY doesn't keep the folders."""
    folders: dict[str, list[str]] = {}
    for path in paths:
        folders.setdefault(path.rpartition("/")[0], []).append(path)
    instructions = []
    for folder, group in folders.items():
        target = f"./{folder}/" if folder else "./"
        if any(" " in path for path in group):
            listed = ", ".join(f'"{path}"' for path in [*group, target])
            instructions.append(f"COPY [{listed}]")
        else:
            instructions.append(f"COPY {' '.join(group)} {target}")
    return instructions


def _is_older(version: str, limit: str) -> bool:
    def numbers(text: str) -> list[int]:
        return [int(part) for part in text.split(".")]

    return numbers(version) < numbers(limit)


def _python_install(settings: ContainerSettings) -> dict[str, object]:
    """Return the tool to install first, if any, and the install commands."""
    version = settings.version
    tool = None
    match settings.package_manager:
        case PackageManager.POETRY:
            number = POETRY.get(version, NEWEST_POETRY)
            if settings.manager_version and _is_older(settings.manager_version, number):
                number = settings.manager_version
            tool = f"poetry=={number}"
            groups = "--no-dev" if _is_older(number, "1.2") else "--only main"
            command = f"poetry install {groups} --no-root --no-interaction"
        case PackageManager.PIPENV:
            tool = f"pipenv=={PIPENV.get(version, NEWEST_PIPENV)}"
            command = (
                "pipenv sync" if settings.lockfile else "pipenv install --skip-lock"
            )
        case PackageManager.UV:
            locked = " --frozen" if settings.lockfile else ""
            command = f"uv sync{locked} --no-dev --no-install-project"
        case _:
            requirements = [
                path for path in settings.install_files if path.endswith(".txt")
            ]
            if requirements:
                command = f"pip install --requirement {_shell_word(requirements[0])}"
            else:
                command = "pip install ." if settings.install_files else ""
    if version == "2.7":
        tool = f"virtualenv=={VIRTUALENV}" + (f" {tool}" if tool else "")
    return {
        "tool": tool,
        "command": command,
        "create": "virtualenv /venv" if version == "2.7" else "python -m venv /venv",
    }


def _shell_word(path: str) -> str:
    return f"'{path}'" if re.search(r"[^\w./-]", path) else path


def _node_install(settings: ContainerSettings) -> dict[str, object]:
    version = settings.manager_version
    locked = settings.lockfile is not None
    match settings.package_manager:
        case PackageManager.PNPM:
            return {
                "tool": f"pnpm@{version or '10.34.10'}",
                "command": "pnpm install" + (" --frozen-lockfile" if locked else ""),
                "prune": "CI=true pnpm prune --prod --ignore-scripts",
            }
        case PackageManager.YARN if version and not version.startswith("1"):
            return {
                "tool": f"@yarnpkg/cli-dist@{version}",
                "command": "yarn install" + (" --immutable" if locked else ""),
                "prune": "yarn workspaces focus --all --production",
            }
        case PackageManager.YARN:
            frozen = " --frozen-lockfile" if locked else ""
            return {
                "tool": f"yarn@{version or YARN_CLASSIC}",
                "command": f"yarn install{frozen}",
                "prune": f"yarn install{frozen} --production --ignore-scripts",
            }
    is_old = int(settings.version) < 16 and not version
    omit = "--production" if is_old else "--omit=dev"
    return {
        "tool": f"npm@{version}" if version else None,
        "command": "npm ci" if locked else "npm install",
        "prune": f"npm prune {omit} --ignore-scripts",
    }


def service_environment(
    services: list[Service], variables: list[str]
) -> dict[str, str]:
    """Fill in the variables that the project already uses for its services."""
    environment: dict[str, str] = {}
    databases = [s for s in (Service.POSTGRES, Service.MYSQL) if s in services]
    for service in databases:
        own = "POSTGRES(?:QL)?|PG" if service is Service.POSTGRES else "MYSQL"
        shared = "|DB|DATABASE|SQL|RDS" if service is databases[0] else ""
        prefix = f"(?:{own}{shared})_?"
        port = "5432" if service is Service.POSTGRES else "3306"
        scheme = "postgresql" if service is Service.POSTGRES else "mysql"
        url = f"{scheme}://app:development@{service.value}:{port}/app"
        values = {
            f"{prefix}{_HOST}": service.value,
            f"{prefix}PORT": port,
            f"{prefix}{_USER}": "app",
            f"{prefix}{_PASSWORD}": "development",
            f"{prefix}{_NAME}": "app",
            f"{prefix}(?:URL|URI|DSN)|SQLALCHEMY_DATABASE_URI": url,
        }
        filled = {
            name: value
            for name in variables
            for pattern, value in values.items()
            if re.fullmatch(pattern, name, re.IGNORECASE)
        }
        default = "DATABASE_URL" if service is databases[0] else "MYSQL_URL"
        environment |= filled or {default: url}

    if Service.REDIS in services:
        values = {
            r"REDIS_?HOST(?:NAME)?": "redis",
            r"REDIS_?PORT": "6379",
            r"REDIS_?(?:URL|URI)|CELERY_BROKER(?:_URL)?|CELERY_RESULT_BACKEND"
            r"|CACHE_URL|BROKER_URL": "redis://redis:6379/0",
        }
        filled = {
            name: value
            for name in variables
            for pattern, value in values.items()
            if re.fullmatch(pattern, name, re.IGNORECASE)
        }
        environment |= filled or {"REDIS_URL": "redis://redis:6379/0"}
    return environment
