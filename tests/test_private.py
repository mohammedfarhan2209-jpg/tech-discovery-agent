import secrets
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from backend import main, private

ORIGIN = "https://agent.example.test:8443"
HEADERS = {"Origin": ORIGIN}


@pytest.fixture
def owner(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<body>Private test dashboard</body>")
    monkeypatch.setattr(private, "dist", tmp_path)
    token = secrets.token_hex(32)
    clock = Mock(return_value=0)
    access = private.Access(ORIGIN, token.encode(), clock)
    with TestClient(
        main.build_app(access), base_url=ORIGIN, follow_redirects=False
    ) as client:
        yield client, token, clock


def login(client, token):
    return client.post("/auth/login", data={"token": token}, headers=HEADERS)


@pytest.mark.parametrize(
    "path",
    [
        "/api/discovery/status",
        "/api/ideas",
        "/api/candidates",
        "/api/history/1",
        "/api/health",
        "/api/intelligence/verified",
        "/api/simulation/supported",
        "/api/intelligence/emerging",
        "/index.html",
        "/assets/main.js",
    ],
)
def test_auth_before_routes(owner, path):
    client, _, _ = owner
    response = client.get(path)
    assert response.status_code == 401 and not response.content
    assert response.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]


def test_login_cookie_rotation_revocation_and_expiry(owner):
    client, token, clock = owner
    assert "Sign in" in client.get("/").text
    result = login(client, token)
    assert result.status_code == 303 and result.headers["location"] == "/"
    cookie = result.headers["set-cookie"]
    assert token not in cookie and "Domain=" not in cookie
    for flag in ("Secure", "HttpOnly", "SameSite=strict", "Path=/", "__Host-tda="):
        assert flag in cookie
    old = client.cookies[private.COOKIE]
    assert "Private test dashboard" in client.get("/").text
    assert client.get("/api/simulation/supported").status_code == 200
    login(client, token)
    assert old != client.cookies[private.COOKIE]

    def replay(value):
        return client.get(
            "/api/health", headers={"cookie": private.COOKIE + "=" + value}
        )

    assert replay(old).status_code == 401
    current = client.cookies[private.COOKIE]
    assert client.post("/auth/logout", headers=HEADERS).status_code == 303
    assert replay(current).status_code == 401
    login(client, token)
    clock.return_value = private.TTL
    assert client.get("/api/health").status_code == 401


def test_origin_protocol_and_method_controls(owner):
    client, token, _ = owner
    assert client.get("http://agent.example.test:8443/").status_code == 400
    assert client.get("/", headers={"Host": "other.test"}).status_code == 400
    for origin in ("null", "https://other.test", "https://agent.example.test"):
        assert (
            client.post(
                "/auth/login", data={"token": token}, headers={"origin": origin}
            ).status_code
            == 403
        )
    assert client.post("/auth/login", data={"token": token}).status_code == 403
    assert (
        client.post("/auth/login", json={"token": token}, headers=HEADERS).status_code
        == 415
    )
    assert login(client, "x" * 256).status_code == 413
    assert client.get("/auth/login").status_code == 401
    login(client, token)
    assert client.post("/auth/logout").status_code == 403
    assert client.post("/api/health", headers=HEADERS).status_code == 405
    assert client.get("/api/simulation/supported").status_code == 200


def test_failed_attempts_throttled(owner):
    client, token, clock = owner
    for _ in range(10):
        assert login(client, "wrong").status_code == 401
    assert login(client, token).status_code == 429
    clock.return_value = 61
    assert login(client, token).status_code == 303


@pytest.mark.parametrize(
    "origin",
    [
        "",
        "http://localhost",
        "https://example.org/",
        "https://example.org:443",
        "https://someone@example.org",
        "https://example.org?redirect=foo",
        "https://example.org:99999",
    ],
)
def test_bad_origin(origin):
    with pytest.raises(ValueError):
        private.Access(origin, b"unused")


def test_private_key_permissions_and_format(tmp_path):
    path = tmp_path / "token"
    with pytest.raises(FileNotFoundError):
        private.read_token(path)
    path.write_text("short")
    path.chmod(0o600)
    with pytest.raises(ValueError):
        private.read_token(path)
    value = secrets.token_hex(32)
    path.write_text(value + "\n")
    assert private.read_token(path) == value.encode()
    link = tmp_path / "link"
    link.symlink_to(path)
    with pytest.raises(OSError):
        private.read_token(link)
    path.chmod(0o644)
    with pytest.raises(ValueError):
        private.read_token(path)
