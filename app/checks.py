"""Builds a project and starts it. Only for a server on the visitor's own computer.

This runs the code of the project, so it stays off unless LOCAL_PROJECTS is set.
"""

import asyncio
import os
import re
import shutil
import tempfile
import time
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

from pydantic import BaseModel

from app.existing.uploads import is_secret
from app.rendering import Files

BUILD_TIMEOUT = 15 * 60
START_TIMEOUT = 90
# Docker ends a container that hasn't stopped after ten seconds.
STOP_LIMIT = 9
MAX_PROJECT_SIZE = 500 * 1024 * 1024
SKIPPED_FOLDERS = {".git", "node_modules", ".venv", "venv", "__pycache__"}
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

# Nothing has to connect from outside, and a taken port would stop the check.
_OVERRIDE = "services:\n  app:\n    ports: !reset []\n"

running = asyncio.Lock()


class Event(BaseModel):
    """A line of output, or the result as the last event."""

    log: str | None = None
    passed: bool | None = None
    message: str | None = None


class CheckError(Exception):
    """The check could not be started. The message is for the visitor."""


def find_project(root: Path, path: str) -> Path:
    """Return the project's folder, which has to be inside the allowed one."""
    root = root.resolve()
    folder = (root / path).resolve()
    if not folder.is_relative_to(root) or not folder.is_dir():
        raise CheckError(f"There is no folder {path} in {root}.")
    return folder


def _copy_project(source: Path, target: Path) -> None:
    size = 0

    def ignore(folder: str, names: list[str]) -> set[str]:
        nonlocal size
        skipped = {name for name in names if name in SKIPPED_FOLDERS or is_secret(name)}
        for name in set(names) - skipped:
            path = Path(folder, name)
            if path.is_symlink() or path.is_file():
                size += path.lstat().st_size
            elif not path.is_dir():
                skipped.add(name)  # Sockets and devices can't be copied.
        if size > MAX_PROJECT_SIZE:
            raise CheckError("The project is larger than 500 MB, so it was not copied.")
        return skipped

    # Links are copied as links, so nothing outside the project is read.
    shutil.copytree(source, target, symlinks=True, ignore=ignore, dirs_exist_ok=True)


def _prepare(folder: Path, source: Path | None, files: Files) -> None:
    if source:
        _copy_project(source, folder)
    for path, content in {**files, "tenon-check.yaml": _OVERRIDE}.items():
        target = folder / path
        # Writing to a link would change the file that it points to.
        target.unlink(missing_ok=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


async def _run(command: list[str], folder: Path) -> AsyncIterator[str | int]:
    """Yield the output line by line, and the exit code at the end."""
    process = await asyncio.create_subprocess_exec(
        *command,
        cwd=folder,
        env={**os.environ, "HOST_PORT": "0"},
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        limit=1024 * 1024,
    )
    try:
        async with asyncio.timeout(BUILD_TIMEOUT):
            while line := await process.stdout.readline():
                yield _ANSI.sub("", line.decode(errors="replace")).rstrip()
            yield await process.wait()
    finally:
        if process.returncode is None:
            process.terminate()
            await process.wait()


async def _finish(command: list[str], folder: Path) -> int:
    code = 1
    async for output in _run(command, folder):
        if isinstance(output, int):
            code = output
    return code


async def check_project(
    files: Files, compose_files: list[str], source: Path | None = None
) -> AsyncIterator[Event]:
    """Build the production image, wait until it is healthy, then stop it."""
    async with running:
        name = f"tenon-check-{uuid.uuid4().hex[:8]}"
        with tempfile.TemporaryDirectory(prefix=f"{name}-") as temporary:
            folder = Path(temporary)
            compose = [
                "docker",
                "compose",
                "--project-name",
                name,
                "--progress",
                "plain",
            ]
            for file in [*compose_files, "tenon-check.yaml"]:
                compose += ["--file", file]
            try:
                await asyncio.to_thread(_prepare, folder, source, files)
                async for event in _check(compose, folder):
                    yield event
            except CheckError as error:
                yield Event(passed=False, message=str(error))
            except FileNotFoundError:
                yield Event(passed=False, message="Docker is not installed here.")
            except TimeoutError:
                yield Event(
                    passed=False, message="The build took more than 15 minutes."
                )
            finally:
                down = [
                    *compose,
                    "down",
                    "--volumes",
                    "--rmi",
                    "local",
                    "--timeout",
                    "1",
                ]
                if shutil.which("docker"):
                    # Also when the visitor leaves the page in the middle.
                    await asyncio.shield(_finish(down, folder))


async def _check(compose: list[str], folder: Path) -> AsyncIterator[Event]:
    up = ["up", "--build", "--detach", "--wait", "--wait-timeout", str(START_TIMEOUT)]
    code = 1
    async for output in _run([*compose, *up], folder):
        if isinstance(output, int):
            code = output
        else:
            yield Event(log=output)
    if code:
        async for output in _run(
            [*compose, "logs", "--no-color", "--tail", "60"], folder
        ):
            if isinstance(output, str):
                yield Event(log=output)
        yield Event(
            passed=False,
            message="The image didn't build, or the application didn't become healthy. "
            "The last lines of the output say why.",
        )
        return

    started = time.monotonic()
    await _finish([*compose, "stop", "app"], folder)
    seconds = time.monotonic() - started
    if seconds > STOP_LIMIT:
        yield Event(
            passed=False,
            message="The application started, but it ignored the stop signal and had to "
            "be ended after ten seconds.",
        )
        return
    yield Event(
        passed=True,
        message=f"The image was built, the application started and passed its check, and "
        f"it stopped in {seconds:.1f} seconds.",
    )
