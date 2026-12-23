"""Detects how a Node.js project is installed, built and started."""

import json
import re

from app.existing.evidence import (
    Findings,
    detect_health,
    detect_services,
    detect_version,
    dockerfile_instruction,
    dockerfile_version,
    port_in,
    procfile_command,
    search_sources,
    table,
    warn_about_local_address,
)
from app.existing.uploads import ProjectFiles
from app.images import Service, Stack

SERVICE_CLIENTS = {
    Service.POSTGRES: {"pg", "postgres", "pg-promise", "@prisma/adapter-pg"},
    Service.MYSQL: {"mysql", "mysql2"},
    Service.REDIS: {"redis", "ioredis", "bull", "bullmq", "connect-redis"},
}
_COMPILED = ["build-essential", "python3"]
SYSTEM_PACKAGES = {
    "bcrypt": (_COMPILED, []),
    "sqlite3": (_COMPILED, []),
    "better-sqlite3": (_COMPILED, []),
    "argon2": (_COMPILED, []),
    "node-sass": (_COMPILED, []),
    "node-rdkafka": (_COMPILED, []),
    "@prisma/client": (["openssl"], ["openssl"]),
    "puppeteer-core": ([], ["chromium"]),
    "fluent-ffmpeg": ([], ["ffmpeg"]),
}
LOCKFILES = {
    "package-lock.json": "npm",
    "npm-shrinkwrap.json": "npm",
    "yarn.lock": "yarn",
    "pnpm-lock.yaml": "pnpm",
}
# Files that change how a package manager installs.
MANAGER_FILES = (".npmrc", ".yarnrc.yml", ".yarnrc", "pnpm-workspace.yaml")
LTS_NAMES = {
    "carbon": "8",
    "dubnium": "10",
    "erbium": "12",
    "fermium": "14",
    "gallium": "16",
    "hydrogen": "18",
    "iron": "20",
    "jod": "22",
    "krypton": "24",
}
# Where each bundler writes a site that needs no server of its own.
STATIC_BUILDS = {
    "vite": "dist",
    "react-scripts": "build",
    "@vue/cli-service": "dist",
    "parcel": "dist",
}
SERVERS = {
    "express",
    "fastify",
    "koa",
    "@nestjs/core",
    "@hapi/hapi",
    "next",
    "nuxt",
    "hono",
}
DEVELOPMENT_TOOLS = r"\b(nodemon|ts-node-dev|tsx watch|react-scripts start|vite( dev| serve)?$|webpack(-dev-server| serve))"


def detect_node(files: ProjectFiles) -> Findings:
    findings = Findings(files, Stack.NODE)
    package = _read_package(files)
    if not package:
        findings.warn(
            "package.json can't be read",
            "It isn't valid JSON, so most settings have to be entered by hand.",
        )
    dependencies = {
        str(name): (
            "package.json",
            files.line_of("package.json", re.escape(f'"{name}"')),
        )
        for group in ("dependencies", "devDependencies", "optionalDependencies")
        for name in table(package, group)
    }
    scripts = {
        name: command
        for name, command in table(package, "scripts").items()
        if isinstance(command, str)
    }
    _detect_version(findings, package)
    _detect_install(findings, package, scripts)
    sources = files.matching(r".+\.(js|mjs|cjs|ts|mts)")
    _detect_commands(findings, package, scripts, dependencies.keys(), sources)
    if findings.settings["static_folder"]:
        findings.found("health_path", "/", note="nginx serves the built files")
    else:
        detect_health(findings, sources)
        warn_about_local_address(findings, sources)
    detect_services(findings, dependencies, SERVICE_CLIENTS)
    _detect_system_packages(findings, dependencies)
    return findings


def _read_package(files: ProjectFiles) -> dict:
    try:
        package = json.loads(files.get("package.json"))
    except (ValueError, RecursionError):
        return {}
    return package if isinstance(package, dict) else {}


def _detect_version(findings: Findings, package: dict) -> None:
    files = findings.files
    declarations: list[tuple[str, int | None, str]] = []
    for path in (".nvmrc", ".node-version"):
        declared = files.get(path).strip().splitlines()[:1]
        if declared:
            name = declared[0].strip().removeprefix("lts/").lower()
            declarations.append((path, 1, LTS_NAMES.get(name, name)))
    tools = re.search(
        r"^nodejs\s+(\d[\d.]*)", files.get(".tool-versions"), re.MULTILINE
    )
    if tools:
        line = files.line_of(".tool-versions", "^nodejs")
        declarations.append((".tool-versions", line, tools[1]))
    volta = table(package, "volta").get("node")
    if isinstance(volta, str):
        line = files.line_of("package.json", '"volta"')
        declarations.append(("package.json", line, volta))
    declarations += dockerfile_version(files, "node")
    engine = table(package, "engines").get("node")
    if isinstance(engine, str):
        line = files.line_of("package.json", '"node"')
        declarations.append(("package.json", line, engine))
    # Names such as "lts/*" and "node" don't say which version it is.
    detect_version(
        findings, [entry for entry in declarations if re.search(r"\d", entry[2])]
    )


def _detect_install(findings: Findings, package: dict, scripts: dict[str, str]) -> None:
    files = findings.files
    locks = [name for name in LOCKFILES if name in files]
    declared = re.match(
        r"(npm|yarn|pnpm)@(\d+(?:\.\d+){0,2})", str(package.get("packageManager"))
    )
    settings = findings.settings
    settings["manager_version"] = declared[2] if declared else None

    if declared:
        line = files.line_of("package.json", '"packageManager"')
        findings.found("package_manager", declared[1], "package.json", line)
    elif len({LOCKFILES[name] for name in locks}) > 1:
        findings.check(
            "package_manager",
            LOCKFILES[locks[0]],
            f"The project has {' and '.join(locks)}. Confirm which one is up to date "
            "and delete the other.",
            locks[0],
        )
    elif locks:
        findings.found("package_manager", LOCKFILES[locks[0]], locks[0])
    else:
        findings.check(
            "package_manager", "npm", "There is no lockfile, so npm is assumed."
        )
    manager = settings["package_manager"]
    if manager not in {LOCKFILES[name] for name in locks}:
        findings.warn(
            "There is no lockfile",
            "Two builds can install different package versions. Run the install "
            "command where the application works today and commit the lockfile.",
        )

    settings["install_files"] = [
        path
        for path in (
            "package.json",
            *LOCKFILES,
            *MANAGER_FILES,
        )
        if path in files
    ]
    if manager == "yarn" and re.search(
        r"^__metadata:", files.get("yarn.lock"), re.MULTILINE
    ):
        settings["manager_version"] = settings["manager_version"] or "4"
    if manager == "pnpm" and not settings["manager_version"]:
        lock = re.search(
            r"^lockfileVersion: '?(\d+)", files.get("pnpm-lock.yaml"), re.MULTILINE
        )
        settings["manager_version"] = {"5": "7", "6": "8"}.get(
            lock[1] if lock else "", "10"
        )
    if "credentials removed" in files.get(".npmrc"):
        findings.warn(
            "The project uses a private package registry",
            "Its credentials were not sent. Pass them to the install step as a Docker "
            "build secret. Never copy them into the image.",
        )

    hooks = {"preinstall", "install", "postinstall", "prepare"} & scripts.keys()
    versions = [
        version
        for group in ("dependencies", "devDependencies")
        for version in table(package, group).values()
    ]
    local = any(
        re.match(r"(file|link|workspace|patch):", str(version)) for version in versions
    )
    settings["install_needs_source"] = bool(hooks or local or package.get("workspaces"))


def _resolve(scripts: dict[str, str], name: str) -> str:
    """Return what a script runs, so that signals reach the application itself."""
    command = scripts[name].strip()
    command = re.sub(r"^(cross-env\s+)?NODE_ENV=production\s+", "", command)
    inner = re.fullmatch(r"(?:npm run|yarn run|yarn|pnpm run|pnpm) ([\w:-]+)", command)
    if inner and inner[1] in scripts and inner[1] != name:
        return _resolve({k: v for k, v in scripts.items() if k != name}, inner[1])
    return command


def _detect_commands(
    findings: Findings,
    package: dict,
    scripts: dict[str, str],
    packages,
    sources: list[str],
) -> None:
    files = findings.files
    settings = findings.settings
    manager = settings["package_manager"]
    settings["static_folder"] = None

    def script_line(name: str) -> int | None:
        return files.line_of("package.json", re.escape(f'"{name}"') + r"\s*:")

    if "build" in scripts:
        findings.found(
            "build_command",
            f"{manager} run build",
            "package.json",
            script_line("build"),
        )
    else:
        findings.found("build_command", "", note="package.json has no build script")

    development = next(
        (name for name in ("dev", "start:dev", "develop", "serve") if name in scripts),
        None,
    )
    settings["dev_command"] = f"{manager} run {development}" if development else ""

    bundler = next((name for name in STATIC_BUILDS if name in packages), None)
    start = _resolve(scripts, "start") if "start" in scripts else ""
    if (
        bundler
        and "build" in scripts
        and not SERVERS & set(packages)
        and (not start or re.search(DEVELOPMENT_TOOLS, start))
        and "Procfile" not in files
    ):
        _use_static_site(findings, bundler, scripts, development)
        return

    web = procfile_command(findings)
    docker_file, docker_line, docker_command = dockerfile_instruction(files, "CMD")
    production = next(
        (n for n in ("start:prod", "start:production") if n in scripts), None
    )
    entry = package.get("main")
    if web:
        findings.found("start_command", web[0], "Procfile", web[1])
    elif production:
        findings.found(
            "start_command",
            _resolve(scripts, production),
            "package.json",
            script_line(production),
        )
    elif start:
        watched = re.match(r"nodemon\s+(\S+\.[cm]?js)$", start)
        if watched:
            findings.check(
                "start_command",
                f"node {watched[1]}",
                "The start script uses nodemon, which is for development.",
                "package.json",
                script_line("start"),
            )
        elif re.search(DEVELOPMENT_TOOLS, start):
            findings.check(
                "start_command",
                start,
                "This starts a development server. Enter the production command.",
                "package.json",
                script_line("start"),
            )
        else:
            findings.found("start_command", start, "package.json", script_line("start"))
    elif docker_command:
        words = re.findall(r'"([^"]*)"', docker_command)
        command = " ".join(words) if docker_command.startswith("[") else docker_command
        findings.found("start_command", command, docker_file, docker_line)
    elif isinstance(entry, str) and entry.removeprefix("./") in files:
        findings.check(
            "start_command",
            f"node {entry.removeprefix('./')}",
            "package.json has no start script, but names this as its main file.",
            "package.json",
            files.line_of("package.json", '"main"'),
        )
    else:
        candidates = files.matching(r"(server|app|index|main)\.[cm]?js")
        if len(candidates) == 1:
            findings.check(
                "start_command",
                f"node {candidates[0]}",
                "package.json has no start script. This is the only likely entry file.",
                candidates[0],
            )
        else:
            findings.missing(
                "start_command",
                "package.json has no start script. Enter the command that starts the "
                "application.",
            )
    if not development:
        settings["dev_command"] = _watch_command(findings)
    _detect_port(findings, sources)


def _watch_command(findings: Findings) -> str:
    """Restart on changes where Node.js can do it itself, from version 18."""
    command = findings.settings["start_command"] or ""
    version = findings.settings["version"]
    if version and int(version) >= 18 and command.startswith("node "):
        return command.replace("node ", "node --watch ", 1)
    return command


def _use_static_site(
    findings: Findings, bundler: str, scripts: dict[str, str], development: str | None
) -> None:
    line = findings.files.line_of("package.json", re.escape(f'"{bundler}"'))
    folder = STATIC_BUILDS[bundler]
    configured = search_sources(
        findings.files,
        findings.files.matching(r"(vite|vue)\.config\.[cm]?[jt]s"),
        r"(?:outDir|outputDir):\s*[\"']\.?/?([\w/-]+)[\"']",
    )
    if configured:
        findings.found("static_folder", configured[2], configured[0], configured[1])
    else:
        findings.check(
            "static_folder",
            folder,
            f"{bundler} writes the site here unless its configuration says otherwise. "
            "nginx serves this folder in production.",
            "package.json",
            line,
        )
    settings = findings.settings
    script = development or ("start" if "start" in scripts else "")
    if script:
        manager = settings["package_manager"]
        settings["dev_command"] = f"{manager} run {script}"
        if bundler == "vite":
            separator = " --" if manager == "npm" else ""
            settings["dev_command"] += f"{separator} --host 0.0.0.0 --port $PORT"
    findings.found("start_command", "", note="nginx serves the built files")
    findings.found("port", 8080, note="The port of the nginx image")
    findings.warn(
        "Settings are fixed when the site is built",
        "Variables that the bundler reads, such as VITE_API_URL, end up in the public "
        "files. Never put a secret in them.",
    )


def _detect_port(findings: Findings, sources: list[str]) -> None:
    command = findings.settings["start_command"] or ""
    evidence = findings.evidence["start_command"]
    stated = port_in(command)
    file, line, exposed = dockerfile_instruction(findings.files, "EXPOSE")
    match = search_sources(
        findings.files,
        sources,
        r"(?:PORT\b[^\n\d]{0,20}|\bport\s*[:=]\s*|listen\(\s*)(\d{4,5})\b",
    )
    if stated:
        findings.found("port", stated, evidence.file, evidence.line)
    elif match:
        findings.found("port", int(match[2]), match[0], match[1])
    elif re.fullmatch(r"\d{4,5}", exposed):
        findings.found("port", int(exposed), file, line)
    elif re.match(r"(next|nuxt|nest)\b", command):
        findings.found("port", 3000, note="The default of the framework")
    else:
        findings.check(
            "port",
            None,
            "No port was found. Leave this empty only if nothing connects to the "
            "application.",
        )


def _detect_system_packages(
    findings: Findings, dependencies: dict[str, tuple[str, int | None]]
) -> None:
    build: list[str] = []
    runtime: list[str] = []
    reasons = [name for name in SYSTEM_PACKAGES if name in dependencies]
    for name in reasons:
        build += SYSTEM_PACKAGES[name][0]
        runtime += SYSTEM_PACKAGES[name][1]
    version = findings.settings.get("version")
    if version and int(version) < 14:
        # The build tool of these releases only runs on Python 2.
        build = ["python" if package == "python3" else package for package in build]
    note = f"Needed by {', '.join(reasons)}" if reasons else "No package needs one"
    file, line = dependencies[reasons[0]] if reasons else (None, None)
    findings.found("build_packages", list(dict.fromkeys(build)), file, line, note)
    findings.found("runtime_packages", list(dict.fromkeys(runtime)), file, line, note)
