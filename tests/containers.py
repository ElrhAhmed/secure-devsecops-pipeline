"""Runs a project with Docker Compose for the tests that need real containers."""

import subprocess
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class Containers:
    def __init__(self, folder: Path, *files: str) -> None:
        self.folder = folder
        names = [part for file in files for part in ("--file", file)]
        self.command = ["docker", "compose", "--project-name", self._name(), *names]

    @staticmethod
    def _name() -> str:
        return f"tenon-test-{uuid.uuid4().hex[:8]}"

    def run(self, *arguments: str) -> str:
        result = subprocess.run(
            [*self.command, *arguments],
            cwd=self.folder,
            capture_output=True,
            check=False,
            text=True,
            timeout=400,
        )
        output = result.stdout + result.stderr
        assert result.returncode == 0, output[-6000:]
        return result.stdout.strip()

    def get(self, port: int, path: str) -> tuple[int, str]:
        address = self.run("port", "app", str(port))
        try:
            with urllib.request.urlopen(f"http://{address}{path}", timeout=5) as reply:
                return reply.status, reply.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode()

    def wait_for(self, port: int, path: str, text: str) -> None:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            try:
                if text in self.get(port, path)[1]:
                    return
            except OSError:
                pass
            time.sleep(0.5)
        raise AssertionError(f"{path} never contained {text!r}")

    def seconds_to_stop(self) -> float:
        started = time.monotonic()
        self.run("stop", "app")
        return time.monotonic() - started


@contextmanager
def running(folder: Path, *files: str) -> Iterator[Containers]:
    containers = Containers(folder, *files)
    try:
        containers.run("up", "--build", "--detach", "--wait", "--wait-timeout", "120")
        yield containers
    finally:
        subprocess.run(
            [*containers.command, "down", "--volumes", "--rmi", "local"],
            cwd=folder,
            capture_output=True,
            check=False,
            timeout=120,
        )


def write_files(folder: Path, files: dict[str, str]) -> None:
    for path, content in files.items():
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
