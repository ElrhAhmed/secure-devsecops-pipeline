import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import app
from app.routes.pages import SITE_MARKER


@pytest.fixture(autouse=True)
def settings(tmp_path_factory, monkeypatch):
    """Isolated settings, with a stand-in for the built frontend."""
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    frontend = tmp_path_factory.mktemp("frontend")
    (frontend / "index.html").write_text(f"<head>{SITE_MARKER}</head>")
    monkeypatch.setenv("FRONTEND_PATH", str(frontend))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def client():
    return TestClient(app, base_url="http://localhost:8000")
