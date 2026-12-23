"""Turns the commands that people type into the ones a container runs."""

import re
import shlex

# These stop cleanly on their own when Docker asks them to.
_HANDLES_SIGNALS = {"gunicorn", "uvicorn", "hypercorn", "daphne"}
_SHELL_SYNTAX = re.compile(r"[|&;<>()$`*?~]")
_ASSIGNMENT = re.compile(r"[A-Za-z_]\w*=")


def with_port(command: str, port: int | None) -> str:
    if port is None:
        return command
    return re.sub(r"\$\{PORT(?::?-\d+)?\}|\$PORT\b", str(port), command)


def _needs_shell(command: str) -> bool:
    outside_quotes = re.sub(r"'[^']*'|\"[^\"$`]*\"", "", command)
    return bool(_SHELL_SYNTAX.search(outside_quotes))


def exec_form(command: str, port: int | None) -> list[str]:
    """Return the command as a list, without a shell in front where possible."""
    command = with_port(command, port).removeprefix("exec ")
    if not _needs_shell(command):
        try:
            words = shlex.split(command)
        except ValueError:
            words = []
        if words:
            return ["env", *words] if _ASSIGNMENT.match(words[0]) else words
    has_several = re.search(r"[|&;]", command) or _ASSIGNMENT.match(command)
    return ["sh", "-c", command if has_several else f"exec {command}"]


def handles_signals(command: list[str]) -> bool:
    words = [word for word in command if word != "env" and not _ASSIGNMENT.match(word)]
    return bool(words) and words[0] in _HANDLES_SIGNALS


def health_command(
    is_python: bool, version: str, port: int, path: str | None
) -> list[str]:
    """Use the runtime itself, because slim images have neither curl nor wget."""
    if is_python and path:
        module = "urllib2" if version == "2.7" else "urllib.request"
        url = f"http://127.0.0.1:{port}{path}"
        return ["python", "-c", f"import {module} as r; r.urlopen('{url}', timeout=2)"]
    if is_python:
        connect = f"socket.create_connection(('127.0.0.1', {port}), 2)"
        return ["python", "-c", f"import socket; {connect}"]
    if path:
        request = (
            f"require('http').get('http://127.0.0.1:{port}{path}', "
            "(r) => process.exit(r.statusCode < 400 ? 0 : 1))"
        )
    else:
        request = f"require('net').connect({port}, '127.0.0.1', () => process.exit(0))"
    return ["node", "-e", f"{request}.on('error', () => process.exit(1))"]
