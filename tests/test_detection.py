import json

import pytest
from pydantic import ValidationError

from app.existing.detect import UnknownProject
from app.existing.settings import Status
from app.existing.versions import runtime_for
from app.images import Stack
from tests.samples import detect_files, read_sample, upload

EXPECTED = {
    "flask-python2": {
        "version": "2.7",
        "package_manager": "pip",
        "start_command": "gunicorn shop:app --bind 0.0.0.0:$PORT",
        "port": 5000,
        "health_path": "/healthz",
        "services": ["postgres"],
        "runtime_packages": ["libpq5"],
    },
    "django-split": {
        "version": "3.8",
        "install_files": ["requirements/production.txt", "requirements/base.txt"],
        "start_command": "gunicorn site_config.wsgi:application --bind 0.0.0.0:$PORT",
        "dev_command": "python manage.py runserver 0.0.0.0:$PORT",
        "port": 8000,
        "services": ["redis"],
    },
    "fastapi-poetry": {
        "version": "3.12",
        "package_manager": "poetry",
        "manager_version": "2.5.3",
        "start_command": "uvicorn main:app --host 0.0.0.0 --port $PORT",
        "health_path": "/health",
    },
    "fastapi-uv-src": {
        "version": "3.13",
        "package_manager": "uv",
        "start_command": "uvicorn service.api:app --app-dir src "
        "--host 0.0.0.0 --port $PORT",
    },
    "flask-pipenv": {
        "version": "3.11",
        "package_manager": "pipenv",
        "start_command": "gunicorn 'web:create_app()' --bind 0.0.0.0:$PORT",
        "dev_command": "env FLASK_APP='web:create_app()' FLASK_DEBUG=1 "
        "flask run --host 0.0.0.0 --port $PORT",
        "port": 5000,
    },
    "express-node10": {
        "version": "10",
        "package_manager": "npm",
        "start_command": "node server.js",
        "port": 3000,
    },
    "typescript-yarn": {
        "version": "16",
        "package_manager": "yarn",
        "manager_version": None,
        "build_command": "yarn run build",
        "start_command": "node dist/server.js",
        "port": 4000,
    },
    "fastify-pnpm": {
        "version": "22",
        "package_manager": "pnpm",
        "manager_version": "10.34.10",
        "start_command": "node index.js",
        "dev_command": "node --watch index.js",
        "health_path": "/health",
    },
    "http-yarn-berry": {
        "version": "20",
        "package_manager": "yarn",
        "manager_version": "4.19.0",
        "start_command": "node app.js",
    },
    "vite-static": {
        "version": "24",
        "static_folder": "dist",
        "build_command": "npm run build",
        "port": 8080,
    },
    "script-bare": {"version": None, "start_command": "python work.py", "port": None},
}


@pytest.mark.parametrize("name", EXPECTED)
def test_sample_projects(name):
    settings = detect_files(read_sample(name), name).settings

    assert {key: settings[key] for key in EXPECTED[name]} == EXPECTED[name]


def package(**content) -> dict[str, str]:
    return {"package.json": json.dumps(content, indent=2)}


def titles(detection) -> str:
    return " / ".join(notice.title for notice in detection.notices)


def test_answers_name_the_line_they_came_from():
    evidence = detect_files(read_sample("flask-python2")).evidence

    assert (evidence["version"].file, evidence["version"].line) == ("runtime.txt", 1)
    assert (evidence["start_command"].file, evidence["start_command"].line) == (
        "Procfile",
        1,
    )
    assert (evidence["services"].file, evidence["services"].line) == (
        "requirements.txt",
        4,
    )
    assert evidence["version"].status is Status.FOUND


def test_nothing_is_guessed_without_a_version():
    detection = detect_files(read_sample("script-bare"))

    assert detection.evidence["version"].status is Status.MISSING
    assert detection.evidence["start_command"].status is Status.CHECK
    assert "not fixed" in titles(detection)


def test_unsupported_runtimes_are_kept_and_reported():
    detection = detect_files(read_sample("express-node10"))

    assert detection.settings["version"] == "10"
    assert "Node.js 10 no longer gets security fixes" in titles(detection)


def test_a_range_has_to_be_confirmed():
    detection = detect_files(package(engines={"node": ">=18"}))

    assert detection.evidence["version"].status is Status.CHECK


def test_python_2_syntax_is_recognized():
    detection = detect_files({"requirements.txt": "", "app.py": 'print "hi"\n'})

    assert detection.settings["version"] == "2.7"
    assert detection.evidence["version"].status is Status.CHECK


@pytest.mark.parametrize(
    ("stack", "declared", "version", "exact"),
    [
        ("python", "3.9.13", "3.9", True),
        ("python", "==3.10.*", "3.10", True),
        ("python", ">=3.8,<3.10", "3.9", False),
        ("python", "~=3.11", "3.14", False),
        ("python", "~3.11", "3.11", True),
        ("python", "^3.12", "3.14", False),
        ("python", "3.5", None, False),
        ("node", "v18.12.1", "18", True),
        ("node", "14.x", "14", True),
        ("node", "^16.13.0", "16", True),
        ("node", ">=20 <23", "22", False),
        ("node", "12 || 14", "14", False),
        ("node", "14 - 16", "16", False),
        ("node", "11", None, False),
        ("node", "nonsense", None, False),
    ],
)
def test_version_ranges(stack, declared, version, exact):
    runtime, is_exact = runtime_for(Stack(stack), declared)

    assert (runtime.version if runtime else None, is_exact) == (version, exact)


def test_a_version_without_an_image_is_asked_for():
    detection = detect_files({"requirements.txt": "", ".python-version": "3.4.10"})

    assert detection.settings["version"] is None
    assert "3.4.10" in detection.evidence["version"].note


def test_a_folder_with_both_languages_is_asked_about():
    detection = detect_files({**package(), "requirements.txt": "flask==3.0.0"})

    assert detection.settings["stack"] == "python"
    assert detection.evidence["stack"].status is Status.CHECK


def test_conflicting_lockfiles_are_asked_about():
    detection = detect_files({**package(), "yarn.lock": "", "package-lock.json": "{"})

    assert detection.evidence["package_manager"].status is Status.CHECK
    assert "yarn.lock" in detection.evidence["package_manager"].note


def test_an_app_on_localhost_is_reported():
    files = {**package(), "app.js": 'server.listen(3000, "127.0.0.1");\n'}

    assert "only accepts local connections" in titles(detect_files(files))


def test_unsupported_services_are_reported():
    assert "MongoDB" in titles(detect_files(package(dependencies={"mongoose": "8"})))


def test_an_unknown_project_is_explained():
    with pytest.raises(UnknownProject, match=r"package\.json"):
        detect_files({"index.php": "<?php"})


@pytest.mark.parametrize(
    "files",
    [
        {"package.json": "{"},
        {"package.json": "[]"},
        {"package.json": "[" * 100_000},
        {"package.json": '{"scripts": [], "engines": 3, "dependencies": "x"}'},
        {"package.json": '{"scripts": {"start": 1}, "main": {}, "workspaces": 1}'},
        {"pyproject.toml": "[["},
        {"pyproject.toml": "a = " + "[" * 50_000},
        {"pyproject.toml": 'project = 1\n[tool]\npoetry = "x"'},
        {"pyproject.toml": "[project]\ndependencies = 5"},
        {"requirements.txt": "\x00\n-r\n-r ../../../etc/passwd\n==\n[[[\n"},
        {"requirements.txt": "-r requirements.txt"},
        {"Pipfile": "packages = 3"},
        {"setup.py": "install_requires=["},
        {"requirements.txt": "", "Dockerfile": "FROM\nCMD [\nEXPOSE x"},
        {"requirements.txt": "", "Procfile": "web:"},
    ],
)
def test_damaged_files_never_stop_the_detection(files):
    assert detect_files(files).evidence["stack"]


@pytest.mark.parametrize(
    "path",
    [
        "/etc/passwd",
        "../secret.txt",
        "a/../../b",
        "a//b",
        "./a",
        "a\\b",
        "C:/x",
        "a\nb",
        " a",
        "a/" * 12 + "b",
        "x" * 201,
    ],
)
def test_dangerous_paths_are_refused(path):
    with pytest.raises(ValidationError):
        upload("sample", {path: ""})


@pytest.mark.parametrize(
    ("path", "content"),
    [
        (".env", "A=1"),
        ("config/.env.production", ""),
        ("deploy/id_rsa", ""),
        ("server.pem", ""),
        ("credentials.json", ""),
        ("app.py", "KEY = '''-----BEGIN RSA PRIVATE KEY-----"),
        (".npmrc", "//registry.npmjs.org/:_authToken=abc"),
    ],
)
def test_secrets_are_refused(path, content):
    with pytest.raises(ValidationError, match="secret"):
        upload("sample", {path: content})


def test_examples_of_environment_files_are_accepted():
    detection = detect_files(
        {"requirements.txt": "", ".env.example": "A=\nexport B=\n"}
    )

    assert detection.settings["variables"] == ["A", "B"]


def test_too_many_files_are_refused():
    with pytest.raises(ValidationError):
        upload("sample", {f"{number}.py": "" for number in range(201)})


def test_api_reports_an_unknown_project(client):
    response = client.post("/api/existing/detect", json={"folder": "x", "files": []})

    assert response.status_code == 422
    assert "No Python or Node.js project" in response.json()["detail"]
