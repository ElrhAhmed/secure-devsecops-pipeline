import pytest


def test_health_endpoint(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_version_endpoint(client):
    response = client.get("/version")

    assert response.status_code == 200
    assert response.json() == {"version": "1.0.0"}


@pytest.mark.parametrize("path", ["/", "/new", "/existing"])
def test_pages_are_served_with_a_strict_policy(client, path):
    response = client.get(path)

    assert response.status_code == 200
    assert '<script type="application/json" id="site">' in response.text
    policy = response.headers["content-security-policy"]
    assert policy.startswith("default-src 'self'")
    assert "unsafe" not in policy


def test_the_product_name_cannot_break_out_of_the_page(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("APP_NAME", "</script><b>")
    get_settings.cache_clear()

    assert "<b>" not in client.get("/").text


def test_a_missing_frontend_is_explained(client, monkeypatch, tmp_path):
    from app.config import get_settings

    monkeypatch.setenv("FRONTEND_PATH", str(tmp_path))
    get_settings.cache_clear()

    response = client.get("/")

    assert response.status_code == 503
    assert "npm run build" in response.json()["detail"]


def test_requests_from_other_websites_are_refused(client):
    spec = {"name": "demo-api"}

    def status(origin):
        headers = {"Origin": origin}
        return client.post(
            "/api/starter/preview", json=spec, headers=headers
        ).status_code

    assert status("http://localhost:8000") == 200
    assert status("https://example.com") == 403
    assert status("null") == 403


def test_large_requests_are_refused(client):
    response = client.post("/api/existing/detect", content=b"x" * (2 * 1024 * 1024 + 1))

    assert response.status_code == 413


def test_invalid_requests_are_explained_without_repeating_them(client):
    response = client.post("/api/starter/preview", json={"name": "<b>hunter2"})

    assert response.status_code == 422
    assert response.json()["field"] == "name"
    assert "hunter2" not in response.text


def test_no_page_loads_scripts_from_elsewhere(client):
    assert client.get("/docs").status_code == 404
