"""Rebuild the lockfiles of the new-project templates after changing a dependency.

Needs uv and npm. Run from the repository root: python -m scripts.update_locks
"""

import itertools
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.images import RUNTIMES, Stack
from app.rendering import render
from app.starter import LOCKS, PLACEHOLDER, VERSIONS, lock_name

COMMANDS = {
    Stack.PYTHON: ("pyproject.toml", "uv.lock", ["uv", "lock", "--quiet"]),
    Stack.NODE: (
        "package.json",
        "package-lock.json",
        ["npm", "install", "--package-lock-only", "--no-audit", "--no-fund"],
    ),
}


def update(stack: Stack, postgres: bool, redis: bool) -> str:
    manifest, lockfile, command = COMMANDS[stack]
    content = render(
        f"starter/{stack}/{manifest}.j2",
        name=PLACEHOLDER,
        description="",
        postgres=postgres,
        redis=redis,
        runtime=RUNTIMES[stack][VERSIONS[stack]],
    )
    name = lock_name(stack, postgres, redis)
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, manifest).write_text(content, encoding="utf-8")
        subprocess.run(command, cwd=folder, check=True)
        (LOCKS / name).write_bytes(Path(folder, lockfile).read_bytes())
    return name


if __name__ == "__main__":
    choices = list(itertools.product(Stack, (False, True), (False, True)))
    with ThreadPoolExecutor(4) as pool:
        for written in pool.map(lambda choice: update(*choice), choices):
            print(written)
