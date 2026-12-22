"""Splits source code into styled tokens for the file preview."""

from functools import lru_cache
from pathlib import PurePosixPath

from pygments.lexer import Lexer
from pygments.lexers import (
    BashLexer,
    DockerLexer,
    JavascriptLexer,
    JsonLexer,
    MarkdownLexer,
    NginxConfLexer,
    PythonLexer,
    TextLexer,
    TOMLLexer,
    YamlLexer,
)
from pygments.token import (
    Comment,
    Generic,
    Keyword,
    Literal,
    Name,
    Number,
    Operator,
    Punctuation,
    String,
)

_BY_SUFFIX: dict[str, type[Lexer]] = {
    ".conf": NginxConfLexer,
    ".js": JavascriptLexer,
    ".json": JsonLexer,
    ".md": MarkdownLexer,
    ".py": PythonLexer,
    ".toml": TOMLLexer,
    ".yaml": YamlLexer,
    ".yml": YamlLexer,
}
_BY_NAME: dict[str, type[Lexer]] = {
    "Dockerfile": DockerLexer,
    "dockerfile": DockerLexer,
    ".dockerignore": BashLexer,
    ".gitignore": BashLexer,
}

# Checked in order, so specific token types come before their parents.
_STYLES = [
    (Comment, "comment"),
    (Keyword, "keyword"),
    (Number, "number"),
    (String, "string"),
    (Literal, "string"),
    (Name.Tag, "name"),
    (Name.Function, "name"),
    (Name.Class, "name"),
    (Name.Decorator, "name"),
    (Name.Builtin, "name"),
    (Generic.Heading, "heading"),
    (Generic.Subheading, "heading"),
    (Punctuation, "punctuation"),
    (Operator, "punctuation"),
]

Line = list[tuple[str, str]]


@lru_cache(maxsize=128)
def highlight_lines(path: str, content: str) -> list[Line]:
    file = PurePosixPath(path)
    lexer_class = _BY_NAME.get(file.name) or _BY_SUFFIX.get(file.suffix, TextLexer)
    lexer = lexer_class(stripnl=False, ensurenl=False)

    lines: list[Line] = [[]]
    for token, text in lexer.get_tokens(content):
        style = next((name for kind, name in _STYLES if token in kind), "")
        for index, part in enumerate(text.split("\n")):
            if index:
                lines.append([])
            if part:
                lines[-1].append((style, part))
    if len(lines) > 1 and not lines[-1]:
        lines.pop()
    return lines
