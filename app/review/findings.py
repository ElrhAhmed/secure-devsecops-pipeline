from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel

from app.existing.settings import ContainerSettings


@dataclass(frozen=True)
class Problem:
    """What a rule found in the text, and the text without the problem."""

    title: str
    why: str
    line: int
    fixed: str | None = None


Rule = Callable[[str, ContainerSettings], Problem | None]


class Finding(BaseModel):
    id: str
    file: str
    title: str
    why: str
    line: int
    # The file before and after this one fix. Empty if it can't be automatic.
    before: str | None = None
    after: str | None = None


def apply_rules(
    path: str,
    content: str,
    rules: dict[str, Rule],
    settings: ContainerSettings,
    declined: set[str],
) -> tuple[str, list[Finding]]:
    """Return the text with every accepted fix, and what each rule found.

    The fixes build on each other, so a rule reads the text that the earlier ones
    left. The line numbers always belong to the visitor's own file.
    """
    findings = []
    current = content
    for name, rule in rules.items():
        original = rule(content, settings)
        if original is None:
            continue
        finding = Finding(
            id=name,
            file=path,
            title=original.title,
            why=original.why,
            line=original.line,
        )
        problem = rule(current, settings)
        if problem and problem.fixed is not None:
            finding.before, finding.after = current, problem.fixed
            if name not in declined:
                current = problem.fixed
        findings.append(finding)
    return current, findings
