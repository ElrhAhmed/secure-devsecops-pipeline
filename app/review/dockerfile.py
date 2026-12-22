"""Finds common problems in a Dockerfile."""

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache

from app.existing.commands import exec_form, health_command
from app.existing.containerize import copy_instructions
from app.existing.settings import ContainerSettings
from app.images import RUNTIMES, STACK_NAMES, Runtime, Stack
from app.review.findings import Problem, Rule

_KEYWORDS = (
    "ADD|ARG|CMD|COPY|ENTRYPOINT|ENV|EXPOSE|FROM|HEALTHCHECK|LABEL|MAINTAINER|ONBUILD"
    "|RUN|SHELL|STOPSIGNAL|USER|VOLUME|WORKDIR"
)
_SECRET_NAME = re.compile(
    r"\b(\w*(?:PASSWORD|PASSWD|SECRET|TOKEN|API_?KEY|PRIVATE_?KEY|ACCESS_?KEY)\w*)\b",
    re.IGNORECASE,
)
_INSTALL = re.compile(
    r"\b(pip3? install|npm (ci|install|i)|yarn( install)?|pnpm (install|i)|poetry install"
    r"|uv sync|pipenv (install|sync))\b"
)

_COMPILERS = r"\b(build-essential|gcc|g\+\+|make|build-base)(?=\s|=|$)"


@dataclass
class Instruction:
    name: str
    value: str
    # Position in the file. The end is the line after the last one.
    start: int
    end: int


@dataclass
class BuildStage:
    source: Instruction
    image: str
    alias: str
    instructions: list[Instruction] = field(default_factory=list)

    def last(self, *names: str) -> Instruction | None:
        found = [item for item in self.instructions if item.name in names]
        return found[-1] if found else None


class Dockerfile:
    def __init__(self, content: str) -> None:
        self.lines = content.splitlines()
        self.stages: list[BuildStage] = []
        for instruction in self._parse():
            if instruction.name == "FROM":
                match = re.match(
                    r"(?:--\S+\s+)*(\S+)(?:\s+AS\s+(\S+))?",
                    instruction.value,
                    re.IGNORECASE,
                )
                image, alias = (match[1], match[2] or "") if match else ("", "")
                self.stages.append(BuildStage(instruction, image, alias.lower()))
            elif self.stages:
                self.stages[-1].instructions.append(instruction)

    def _parse(self) -> list[Instruction]:
        instructions = []
        number = 0
        while number < len(self.lines):
            start = number
            match = re.match(
                rf"\s*({_KEYWORDS})\s+(.*)", self.lines[number], re.IGNORECASE
            )
            number += 1
            if not match:
                continue
            parts = [match[2]]
            while parts[-1].rstrip().endswith("\\") and number < len(self.lines):
                parts[-1] = parts[-1].rstrip()[:-1]
                # Comments and empty lines don't end a continued instruction.
                while number < len(self.lines) and re.match(
                    r"\s*(#|$)", self.lines[number]
                ):
                    number += 1
                if number < len(self.lines):
                    parts.append(self.lines[number])
                    number += 1
            value = " ".join(part.strip() for part in parts)
            heredoc = re.search(r"<<-?[\"']?(\w+)", value)
            if heredoc and match[1].upper() in ("RUN", "COPY", "ADD"):
                while (
                    number < len(self.lines)
                    and self.lines[number].strip() != heredoc[1]
                ):
                    number += 1
                number += 1
            end = min(number, len(self.lines))
            instructions.append(Instruction(match[1].upper(), value, start, end))
        return instructions

    @property
    def final(self) -> BuildStage | None:
        return self.stages[-1] if self.stages else None

    def lineage(self, stage: BuildStage) -> list[BuildStage]:
        """Return the stage and the earlier ones that it is built on."""
        chain = [stage]
        position = next(i for i, s in enumerate(self.stages) if s is stage)
        earlier = self.stages[:position]
        while earlier:
            parent = next(
                (s for s in earlier if s.alias == chain[-1].image.lower()), None
            )
            if parent is None:
                break
            chain.append(parent)
            earlier = self.stages[: self.stages.index(parent)]
        return chain

    def text(self, instruction: Instruction) -> str:
        return "\n".join(self.lines[instruction.start : instruction.end])

    def replace(self, *edits: tuple[int, int, str]) -> str:
        """Replace ranges of lines. An empty range inserts before its line."""
        lines = list(self.lines)
        for start, end, text in sorted(edits, reverse=True):
            lines[start:end] = text.split("\n")
        return "\n".join(lines) + "\n"


@lru_cache(maxsize=16)
def parse(content: str) -> Dockerfile:
    """Every rule reads the same text, so it is only parsed once."""
    return Dockerfile(content)


def _official(image: str) -> tuple[Stack, str] | None:
    """Return the stack and tag of an official Python or Node.js image."""
    match = re.fullmatch(
        r"(?:docker\.io/)?(?:library/)?(python|node)(?::([\w.-]+))?(@sha256:\w+)?",
        image,
    )
    return (Stack(match[1]), match[2] or "latest") if match else None


def _runtime(tag: str, stack: Stack) -> tuple[Runtime, str] | None:
    """Return the runtime of a tag, and the rest of the tag."""
    match = re.match(r"(\d+(?:\.\d+)*)(?:-(.+))?$", tag)
    if not match:
        return None
    precision = 2 if stack is Stack.PYTHON else 1
    runtime = RUNTIMES[stack].get(".".join(match[1].split(".")[:precision]))
    return (runtime, match[2] or "") if runtime else None


def _base(dockerfile: Dockerfile) -> tuple[Stack, str] | None:
    if not dockerfile.final:
        return None
    return _official(dockerfile.lineage(dockerfile.final)[-1].image)


def _pinned(image: str) -> str | None:
    """Return the pinned image of the same version and kind, if there is one."""
    official = _official(image)
    found = _runtime(official[1], official[0]) if official else None
    if not found:
        return None
    runtime, rest = found
    if rest in (f"slim-{runtime.suite}", f"{runtime.suite}-slim"):
        rest = "slim"
    return runtime.variants.get(rest or "full")


def moving_image(content: str, settings: ContainerSettings) -> Problem | None:
    dockerfile = parse(content)
    aliases = {stage.alias for stage in dockerfile.stages}
    edits, moving = [], []
    for stage in dockerfile.stages:
        image = stage.image
        if "@" in image or "$" in image or image.lower() in {*aliases, "scratch", ""}:
            continue
        if re.search(r":v?\d+\.\d+\.\d+[^/]*$", image):
            continue
        moving.append(stage)
        pinned = _pinned(image)
        if pinned:
            text = dockerfile.text(stage.source).replace(image, pinned, 1)
            edits.append((stage.source.start, stage.source.end, text))
    if not moving:
        return None
    return Problem(
        title=f"{moving[0].image} can change without notice",
        why="This tag moves to new releases, so tomorrow's build can use another image than "
        "today's. An exact version with its digest always gives the same one."
        + (
            ""
            if len(edits) == len(moving)
            else " Not every image here is known. Look up a digest with `docker buildx "
            "imagetools inspect <image>`."
        ),
        line=moving[0].source.start + 1,
        fixed=dockerfile.replace(*edits) if edits else None,
    )


def unsupported_runtime(content: str, settings: ContainerSettings) -> Problem | None:
    dockerfile = parse(content)
    for stage in dockerfile.stages:
        official = _official(stage.image)
        found = _runtime(official[1], official[0]) if official else None
        if official and found and not found[0].is_supported:
            runtime = found[0]
            name = f"{STACK_NAMES[official[0]]} {runtime.version}"
            return Problem(
                title=f"{name} no longer gets security fixes",
                why=f"Its support ended in {runtime.supported_until:%B %Y}. Upgrading can "
                "break the application, so test it with a newer version first.",
                line=stage.source.start + 1,
            )
    return None


def _writes_everything(copy: Instruction, workdir: str) -> bool:
    words = [word for word in copy.value.split() if not word.startswith("--")]
    targets = {".", "./", workdir, f"{workdir}/"}
    return (
        "--from" not in copy.value
        and len(words) == 2
        and words[0] in (".", "./")
        and (words[1] in targets)
    )


def late_install(content: str, settings: ContainerSettings) -> Problem | None:
    dockerfile = parse(content)
    for stage in dockerfile.stages:
        workdir = "/"
        copy = None
        for instruction in stage.instructions:
            if instruction.name == "WORKDIR":
                workdir = instruction.value.strip().rstrip("/")
            elif instruction.name in ("COPY", "ADD") and _writes_everything(
                instruction, workdir
            ):
                copy = instruction
            elif (
                instruction.name == "RUN"
                and copy
                and _INSTALL.search(instruction.value)
            ):
                fixed = None
                is_simple = not re.search(r"&&|;|\|", instruction.value)
                if (
                    settings.install_files
                    and is_simple
                    and not settings.install_needs_source
                ):
                    manifests = "\n".join(copy_instructions(settings.install_files))
                    fixed = dockerfile.replace(
                        (copy.start, copy.end, manifests),
                        (instruction.end, instruction.end, dockerfile.text(copy)),
                    )
                return Problem(
                    title="Every code change installs all packages again",
                    why="The source code is copied before the packages are installed, so "
                    "Docker can't reuse the installed ones. Copy only the package files "
                    "first.",
                    line=copy.start + 1,
                    fixed=fixed,
                )
    return None


def _change_runs(
    content: str, needs_change, pattern: str, replacement: str, title: str, why: str
) -> Problem | None:
    """Report the RUN instructions that need a change, and change them all."""
    dockerfile = parse(content)
    runs = [
        instruction
        for stage in dockerfile.stages
        for instruction in stage.instructions
        if instruction.name == "RUN" and needs_change(instruction.value)
    ]
    if not runs:
        return None
    edits = [
        (run.start, run.end, re.sub(pattern, replacement, dockerfile.text(run)))
        for run in runs
    ]
    return Problem(title, why, runs[0].start + 1, dockerfile.replace(*edits))


def loose_npm_install(content: str, settings: ContainerSettings) -> Problem | None:
    if settings.lockfile not in ("package-lock.json", "npm-shrinkwrap.json"):
        return None
    pattern = r"\bnpm (?:install|i)(?=\s*($|&&|;|\\|--(?!global)))"
    return _change_runs(
        content,
        lambda value: re.search(pattern, value),
        pattern,
        "npm ci",
        "npm install can ignore the lockfile",
        "`npm install` may choose newer versions than package-lock.json lists. `npm ci` "
        "installs exactly those, and fails if the two files disagree.",
    )


def pip_cache(content: str, settings: ContainerSettings) -> Problem | None:
    if "PIP_NO_CACHE_DIR" in content:
        return None
    return _change_runs(
        content,
        lambda value: (
            re.search(r"\bpip3? install\b", value)
            and "--no-cache-dir" not in value
            and "type=cache" not in value
        ),
        r"\b(pip3?) install\b",
        r"\1 install --no-cache-dir",
        "The image keeps pip's download cache",
        "pip stores a second copy of every package that nothing uses again. The option "
        "makes the image smaller.",
    )


def apt_lists(content: str, settings: ContainerSettings) -> Problem | None:
    return _change_runs(
        content,
        lambda value: (
            re.search(r"\bapt(-get)?\b", value)
            and re.search(r"\binstall\b", value)
            and not re.search(r"\b(npm|pip3?|yarn|pnpm) ", value)
            and "/var/lib/apt/lists" not in value
            and "type=cache" not in value
            and "<<" not in value
        ),
        r"\s*\Z",
        " && \\\\\n    rm -rf /var/lib/apt/lists/*",
        "The image keeps the package lists of apt",
        "They are only needed during the installation. They have to be deleted in the same "
        "instruction, because a later one can't make an earlier layer smaller.",
    )


def separate_apt_update(content: str, settings: ContainerSettings) -> Problem | None:
    dockerfile = parse(content)
    for stage in dockerfile.stages:
        for instruction in stage.instructions:
            if instruction.name == "RUN" and re.fullmatch(
                r"apt(-get)? (-\S+ )*update( -\S+)*", instruction.value.strip()
            ):
                return Problem(
                    title="apt can install from an outdated list",
                    why="Docker caches the update separately, so a later build can ask for "
                    "package versions that no longer exist. Join `apt-get update` and "
                    "`apt-get install` with && in one RUN.",
                    line=instruction.start + 1,
                )
    return None


def add_instruction(content: str, settings: ContainerSettings) -> Problem | None:
    dockerfile = parse(content)
    adds = [
        instruction
        for stage in dockerfile.stages
        for instruction in stage.instructions
        if instruction.name == "ADD"
        and not re.search(
            r"://|git@|\.(tar|tgz|tbz|txz|gz|bz2|xz)\b|--checksum", instruction.value
        )
    ]
    if not adds:
        return None
    edits = [
        (
            add.start,
            add.end,
            re.sub(
                r"^(\s*)ADD\b", r"\1COPY", dockerfile.text(add), flags=re.IGNORECASE
            ),
        )
        for add in adds
    ]
    return Problem(
        title="ADD does more than copy",
        why="ADD also downloads addresses and unpacks archives, which can surprise you. "
        "COPY only copies.",
        line=adds[0].start + 1,
        fixed=dockerfile.replace(*edits),
    )


def secrets(content: str, settings: ContainerSettings) -> Problem | None:
    dockerfile = parse(content)
    for stage in dockerfile.stages:
        for instruction in stage.instructions:
            what = None
            if instruction.name in ("ENV", "ARG"):
                names = re.findall(r"(?:^|\s)(\w+)(?==)", instruction.value)
                names = names or instruction.value.split()[:1]
                # A reference to another variable or an empty value is no secret.
                what = next(
                    (
                        name
                        for name in names
                        if _SECRET_NAME.fullmatch(name)
                        and not re.search(
                            rf"\b{name}=(\"\"|''|\s|$)", instruction.value
                        )
                    ),
                    None,
                )
            elif (
                instruction.name in ("COPY", "ADD")
                and "--from" not in instruction.value
            ):
                match = re.search(
                    r"(?:^|[\s/\"])(\.env(?!\.(?:example|sample|template))[\w.]*|id_rsa|[\w-]+\.pem)\b",
                    instruction.value,
                )
                what = match[1] if match else None
            if what:
                return Problem(
                    title=f"{what} becomes part of the image",
                    why="Everyone who can pull the image can read it, even if a later "
                    "instruction deletes it. Pass it when the container starts, or use "
                    "`RUN --mount=type=secret` if the build needs it. If the image was "
                    "ever shared, replace the secret.",
                    line=instruction.start + 1,
                )
    return None


def shell_command(content: str, settings: ContainerSettings) -> Problem | None:
    dockerfile = parse(content)
    final = dockerfile.final
    for name in ("ENTRYPOINT", "CMD"):
        instruction = final.last(name) if final else None
        if not instruction or instruction.value.lstrip().startswith("["):
            continue
        words = exec_form(instruction.value, settings.port)
        fixed = None
        if words[0] != "sh":
            text = f"{name} {json.dumps(words, ensure_ascii=False)}"
            fixed = dockerfile.replace((instruction.start, instruction.end, text))
        return Problem(
            title="The application can't stop cleanly",
            why="Without brackets, a shell starts the application and doesn't pass the stop "
            "signal on. Docker waits ten seconds and then ends it, which can cut off "
            "requests.",
            line=instruction.start + 1,
            fixed=fixed,
        )
    return None


def development_server(content: str, settings: ContainerSettings) -> Problem | None:
    final = parse(content).final
    command = final.last("CMD") if final else None
    if not command:
        return None
    plain = re.sub(r"[\[\]\",]+", " ", command.value)
    plain = re.sub(r"\s+", " ", plain)
    match = re.search(
        r"flask (?:--\S+ \S+ )*run|manage\.py runserver|nodemon|--reload|npm run dev|yarn dev"
        r"|ts-node-dev",
        plain,
    )
    if not match:
        return None
    return Problem(
        title="The image starts a development server",
        why=f"`{match[0]}` is made for work on the code. It is slow, and it can show "
        "internal details to visitors. Use a production server such as gunicorn or "
        "uvicorn for Python, or start Node.js directly.",
        line=command.start + 1,
    )


def _insertion_point(stage: BuildStage) -> int | None:
    commands = [
        item.start for item in stage.instructions if item.name in ("CMD", "ENTRYPOINT")
    ]
    return min(commands) if commands else None


def root_user(content: str, settings: ContainerSettings) -> Problem | None:
    dockerfile = parse(content)
    final = dockerfile.final
    if not final:
        return None
    chain = dockerfile.lineage(final)
    user = next((found for stage in chain if (found := stage.last("USER"))), None)
    if user and user.value.split(":")[0].strip() not in ("root", "0"):
        return None
    base = _official(chain[-1].image)
    if base is None and (
        not user or re.search("unprivileged|nonroot", chain[-1].image)
    ):
        # Other images can have their own user.
        return None

    position = _insertion_point(final)
    fixed = None
    if base and position is not None:
        stack, tag = base
        if stack is Stack.NODE:
            text = "USER node"
        elif "alpine" in tag:
            text = "RUN adduser -D -u 1000 app\nUSER app"
        else:
            text = "RUN useradd --uid 1000 --create-home app\nUSER app"
        fixed = dockerfile.replace((position, position, text))
    return Problem(
        title="The application runs as root",
        why="Someone who breaks into the application gets full control of the container, "
        "and a better chance to reach the computer behind it. If the application writes "
        "files, also give the new user those folders with `chown`.",
        line=(user or final.source).start + 1,
        fixed=fixed,
    )


def no_health_check(content: str, settings: ContainerSettings) -> Problem | None:
    dockerfile = parse(content)
    final = dockerfile.final
    if not final or any(s.last("HEALTHCHECK") for s in dockerfile.lineage(final)):
        return None
    base = _base(dockerfile)
    if base is None or settings.port is None:
        return None
    position = _insertion_point(final)
    found = _runtime(base[1], base[0])
    command = health_command(
        base[0] is Stack.PYTHON,
        found[0].version if found else settings.version,
        settings.port,
        settings.health_path,
    )
    text = (
        "HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \\\n"
        f"    CMD {json.dumps(command)}"
    )
    return Problem(
        title="Docker can't tell whether the application works",
        why="Without a health check, a container that hangs still counts as running, and "
        "other services can't wait until it is ready.",
        line=final.source.start + 1,
        fixed=dockerfile.replace((position, position, text))
        if position is not None
        else None,
    )


def compiler_in_image(content: str, settings: ContainerSettings) -> Problem | None:
    dockerfile = parse(content)
    final = dockerfile.final
    if not final:
        return None
    for stage in dockerfile.lineage(final):
        for instruction in stage.instructions:
            if (
                instruction.name == "RUN"
                and re.search(r"\b(apt|apt-get|apk)\b", instruction.value)
                and re.search(_COMPILERS, instruction.value)
                and not re.search(r"\b(purge|remove|del)\b", instruction.value)
            ):
                return Problem(
                    title="The final image contains a compiler",
                    why="It makes the image larger and helps an attacker. Compile in an "
                    "earlier stage and copy only the result. New files written here are "
                    "built this way.",
                    line=instruction.start + 1,
                )
    return None


RULES: dict[str, Rule] = {
    "secret-in-image": secrets,
    "root-user": root_user,
    "unsupported-runtime": unsupported_runtime,
    "development-server": development_server,
    "moving-image": moving_image,
    "shell-command": shell_command,
    "no-health-check": no_health_check,
    "late-install": late_install,
    "loose-npm-install": loose_npm_install,
    "separate-apt-update": separate_apt_update,
    "compiler-in-image": compiler_in_image,
    "add-instruction": add_instruction,
    "pip-cache": pip_cache,
    "apt-lists": apt_lists,
}
