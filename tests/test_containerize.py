import json
import re

import pytest
import yaml
from pydantic import ValidationError

from app.existing.commands import exec_form, handles_signals, with_port
from app.existing.containerize import (
    copy_instructions,
    render_containers,
    service_environment,
)
from app.existing.settings import ContainerSettings
from app.images import RUNTIMES, Service, Stack
from app.review.dockerfile import Dockerfile
from tests.samples import SAMPLES, confirm, detect_files, read_sample
from tests.test_starter import ComposeLoader


def make_settings(**changes) -> ContainerSettings:
    values = {
        "name": "shop",
        "stack": "node",
        "version": "24",
        "package_manager": "npm",
        "install_files": ["package.json", "package-lock.json"],
        "start_command": "node server.js",
        "port": 3000,
    }
    return ContainerSettings.model_validate(values | changes)


@pytest.mark.parametrize("sample", sorted(path.name for path in SAMPLES.iterdir()))
def test_files_of_the_samples_are_complete(sample):
    detection = detect_files(read_sample(sample), sample)
    settings = confirm(
        detection, **({"version": "3.9"} if sample == "script-bare" else {})
    )
    files = render_containers(settings)
    dockerfile = Dockerfile(files["Dockerfile"])

    assert [stage.alias for stage in dockerfile.stages][-1] == "production"
    assert "development" in {stage.alias for stage in dockerfile.stages}
    assert "\n\n\n" not in files["Dockerfile"]
    if not settings.static_folder:
        assert dockerfile.final.last("USER").value in ("node", "1000")
        assert json.loads(dockerfile.final.last("CMD").value)
    compose = yaml.load(files["compose.yaml"], ComposeLoader)
    assert compose["services"]["app"]["build"]["target"] == "development"
    assert "**/.env" in files[".dockerignore"]


@pytest.mark.parametrize("stack", Stack)
def test_every_version_can_be_rendered(stack):
    for version, runtime in RUNTIMES[stack].items():
        settings = make_settings(
            stack=stack,
            version=version,
            package_manager="npm" if stack is Stack.NODE else "poetry",
            install_files=[],
            build_packages=["build-essential"],
        )
        content = render_containers(settings)["Dockerfile"]

        assert runtime.image in content
        assert ("no longer gets security fixes" in content) != runtime.is_supported
        assert ("archive.debian.org" in content) == (runtime.suite == "buster")


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("node server.js", ["node", "server.js"]),
        ("exec node server.js", ["node", "server.js"]),
        (
            "gunicorn a:b --bind 0.0.0.0:$PORT",
            ["gunicorn", "a:b", "--bind", "0.0.0.0:80"],
        ),
        ("node . --port ${PORT:-5000}", ["node", ".", "--port", "80"]),
        ("NODE_ENV=x node a.js", ["env", "NODE_ENV=x", "node", "a.js"]),
        ("gunicorn 'web:create_app()'", ["gunicorn", "web:create_app()"]),
        ("env A='b:c()' flask run", ["env", "A=b:c()", "flask", "run"]),
        ("./migrate && node a.js", ["sh", "-c", "./migrate && node a.js"]),
        ("node a.js --name $HOME", ["sh", "-c", "exec node a.js --name $HOME"]),
        ("node 'a", ["sh", "-c", "exec node 'a"]),
    ],
)
def test_commands_avoid_a_shell_where_possible(command, expected):
    assert exec_form(command, 80) == expected


def test_port_is_only_replaced_as_a_whole_word():
    assert with_port("run $PORT $PORTAL", 80) == "run 80 $PORTAL"
    assert with_port("run $PORT", None) == "run $PORT"


def test_servers_that_handle_signals_need_no_helper():
    assert handles_signals(["env", "A=1", "gunicorn", "a:b"])
    assert not handles_signals(["node", "server.js"])


@pytest.mark.parametrize(
    "changes",
    [
        {"start_command": "node a.js\nRUN rm -rf /"},
        {"build_command": "npm run build \\"},
        {"build_command": "cat <<EOF"},
        {"start_command": ""},
        {"version": "24; rm"},
        {"port": 80},
        {"health_path": "/health'; x"},
        {"health_path": "health"},
        {"build_packages": ["gcc && curl"]},
        {"runtime_packages": ["--allow-downgrades"]},
        {"writable_folders": ["../etc"]},
        {"writable_folders": ["$(id)"]},
        {"variables": ["A: b"]},
        {"install_files": ["a\nRUN x"]},
        {"manager_version": "1; x"},
        {"package_manager": "pip"},
        {"static_folder": "dist"},
        {"name": "a\nb"},
    ],
)
def test_values_that_could_change_the_files_are_refused(changes):
    with pytest.raises(ValidationError):
        make_settings(**changes)


def test_commands_are_quoted_for_docker_and_compose():
    settings = make_settings(start_command="""node a.js --title "it's [x]" '$HOME'""")
    content = render_containers(settings)["Dockerfile"]
    command = Dockerfile(content).final.last("CMD").value

    assert json.loads(command) == ["node", "a.js", "--title", "it's [x]", "$HOME"]


def test_files_are_copied_into_their_own_folders():
    assert copy_instructions(["a.txt", "b/c.txt", "b/d.txt", "e f.txt"]) == [
        'COPY ["a.txt", "e f.txt", "./"]',
        "COPY b/c.txt b/d.txt ./b/",
    ]


def test_only_files_of_the_chosen_package_manager_are_copied():
    files = ["package.json", "package-lock.json", "yarn.lock", ".npmrc"]
    content = render_containers(make_settings(install_files=files))["Dockerfile"]

    assert "COPY package.json package-lock.json .npmrc ./" in content


def test_a_missing_lockfile_changes_the_install():
    content = render_containers(make_settings(install_files=["package.json"]))[
        "Dockerfile"
    ]

    assert re.search(r"^RUN npm install$", content, re.MULTILINE)
    assert "npm ci" not in content


def test_existing_variables_are_filled_in():
    environment = service_environment(
        [Service.POSTGRES, Service.REDIS],
        ["DB_HOST", "DB_PASS", "POSTGRES_DB", "SECRET_KEY", "REDIS_HOST"],
    )

    assert environment == {
        "DB_HOST": "postgres",
        "DB_PASS": "development",
        "POSTGRES_DB": "app",
        "REDIS_HOST": "redis",
    }


def test_variables_have_a_default():
    environment = service_environment([Service.POSTGRES, Service.MYSQL], [])

    assert environment["DATABASE_URL"].startswith("postgresql://")
    assert environment["MYSQL_URL"].startswith("mysql://")


def test_folders_can_be_writable():
    content = render_containers(make_settings(writable_folders=["uploads"]))[
        "Dockerfile"
    ]

    assert 'chown -R 1000:1000 "uploads"' in content
