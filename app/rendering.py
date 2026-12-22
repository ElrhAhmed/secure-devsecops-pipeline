"""Renders templates and packs the results into an archive."""

import io
import json
import zipfile
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

Files = dict[str, str]

# Square-bracket delimiters keep Jinja out of the way of Docker and Compose,
# which use curly braces. The output is source code rather than HTML, so HTML
# escaping would corrupt it: values are validated by their models and quoted
# with the filters below.
_environment = Environment(  # nosec B701
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=False,
    block_start_string="[%",
    block_end_string="%]",
    variable_start_string="[[",
    variable_end_string="]]",
    comment_start_string="[#",
    comment_end_string="#]",
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=True,
    undefined=StrictUndefined,
)


def quoted(value: Any) -> str:
    """Return a literal that Python, JavaScript, JSON, YAML and Docker accept."""
    return json.dumps(value, ensure_ascii=False)


_environment.filters["quoted"] = quoted


def render(template: str, **context: Any) -> str:
    return _environment.get_template(template).render(context)


def build_archive(folder: str, files: Files) -> bytes:
    """Return a zip of the files, inside a folder if it has a name."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, content in sorted(files.items()):
            # A fixed timestamp makes the same files produce the same archive.
            name = f"{folder}/{path}" if folder else path
            entry = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, content)
    return buffer.getvalue()
