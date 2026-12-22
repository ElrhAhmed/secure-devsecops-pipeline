"""Matches the version ranges that projects declare against known runtimes."""

import re

from app.images import RUNTIMES, Runtime, Stack

_COMPARATOR = re.compile(
    r"(\^|~=|~>|~|===?|!=|>=|<=|>|<)?\s*v?(\d+(?:\.(?:\d+|[xX*]))*)"
)
Parts = tuple[int, ...]


def _parts(text: str) -> Parts:
    return tuple(int(part) for part in re.findall(r"\d+", text))


def _next(version: Parts, position: int) -> Parts:
    """Return the first version after those that share the leading parts."""
    return (*version[:position], version[position] + 1)


def _matches(version: Parts, operator: str, wanted: Parts, stack: Stack) -> bool:
    match operator:
        case ">=":
            return version >= wanted
        case ">":
            return version > wanted and version[: len(wanted)] != wanted
        case "<":
            return version < wanted
        case "<=":
            return version < wanted or version[: len(wanted)] == wanted
        case "!=":
            return version[: len(wanted)] != wanted
        case "^":
            return wanted <= version < _next(wanted, 0)
        case "~=" | "~>":
            return wanted <= version < _next(wanted, max(len(wanted) - 2, 0))
        case "~":
            position = min(len(wanted) - 1, 1)
            return wanted <= version < _next(wanted, position)
        case _:
            # The patch release is ignored, because the image has the latest one.
            precision = 2 if stack is Stack.PYTHON else 1
            wanted = wanted[:precision]
            return version[: len(wanted)] == wanted


def runtime_for(stack: Stack, declared: str) -> tuple[Runtime | None, bool]:
    """Return the newest runtime that fits, and whether it is the only one."""
    fitting = []
    for runtime in RUNTIMES[stack].values():
        version = _parts(runtime.exact_version)
        for alternative in declared.split("||"):
            hyphen = re.fullmatch(r"\s*v?([\d.]+)\s+-\s+v?([\d.]+)\s*", alternative)
            if hyphen:
                alternative = f">={hyphen[1]} <={hyphen[2]}"
            comparators = _COMPARATOR.findall(alternative)
            if comparators and all(
                _matches(version, operator, _parts(wanted), stack)
                for operator, wanted in comparators
            ):
                fitting.append(runtime)
                break
    supported = [runtime for runtime in fitting if runtime.is_supported]
    chosen = (supported or fitting or [None])[-1]
    return chosen, len(fitting) == 1
