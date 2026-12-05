"""Review fix 5: owner login for the real workspace (§8.11).

The real workspace is disabled (503) until OWNER_PASSWORD_HASH is set, then
requires a session cookie; the demo workspace never requires login. Password
hashing round-trips; sessions expire and can be dropped.
"""

from __future__ import annotations

from anv import auth


# -- password hashing ----------------------------------------------------------


def test_password_hash_roundtrip():
    encoded = auth.hash_password("s3cret-pass")
    assert auth.verify_password("s3cret-pass", encoded)
    assert not auth.verify_password("wrong", encoded)


def test_password_hash_is_salted():
    assert auth.hash_password("same") != auth.hash_password("same")


def test_verify_rejects_garbage():
    assert not auth.verify_password("x", "not-a-hash")
    assert not auth.verify_password("x", "md5$1$abc$def")


# -- the gate ------------------------------------------------------------------


def test_real_disabled_when_no_owner_hash(client, monkeypatch):
    monkeypatch.delenv("OWNER_PASSWORD_HASH", raising=False)
    r = client.get("/api/real/documents")
    assert r.status_code == 503
    assert "not configured" in r.json()["detail"]


def test_real_requires_login_when_hash_set(client, monkeypatch):
    monkeypatch.setenv("OWNER_PASSWORD_HASH", auth.hash_password("pw"))
    r = client.get("/api/real/documents")
    assert r.status_code == 401


def test_login_sets_cookie_and_grants_access(client, monkeypatch):
    monkeypatch.setenv("OWNER_PASSWORD_HASH", auth.hash_password("pw"))
    r = client.post("/api/real/login", json={"password": "pw"})
    assert r.status_code == 200
    set_cookie = r.headers.get("set-cookie", "")
    assert auth.COOKIE_NAME in set_cookie
    assert "HttpOnly" in set_cookie or "httponly" in set_cookie.lower()
    # secure cookies aren't replayed by TestClient over http; send the token
    # explicitly as a real browser would over HTTPS
    token = r.cookies.get(auth.COOKIE_NAME)
    r2 = client.get("/api/real/documents",
                    headers={}) if token is None else None
    # extract the token from Set-Cookie (TestClient may not store secure)
    import re as _re
    m = _re.search(rf"{auth.COOKIE_NAME}=([^;]+)", set_cookie)
    assert m, "session cookie missing from Set-Cookie"
    r2 = client.get("/api/real/documents",
                    cookies={auth.COOKIE_NAME: m.group(1)})
    assert r2.status_code not in (401, 503)


def test_wrong_password_rejected(client, monkeypatch):
    monkeypatch.setenv("OWNER_PASSWORD_HASH", auth.hash_password("pw"))
    r = client.post("/api/real/login", json={"password": "nope"})
    assert r.status_code == 401


def test_login_route_bypasses_gate_itself(client, monkeypatch):
    """Without the bypass you could never log in: /api/real/login must be
    reachable without a session when the hash is configured."""
    monkeypatch.setenv("OWNER_PASSWORD_HASH", auth.hash_password("pw"))
    r = client.post("/api/real/login", json={"password": "pw"})
    assert r.status_code == 200


def test_demo_never_requires_login(client):
    r = client.get("/api/demo/documents")
    assert r.status_code not in (401, 503)


def test_unknown_workspace_still_404(client):
    r = client.get("/api/evil/documents")
    assert r.status_code == 404
    assert r.json() == {"detail": "unknown workspace"}


# -- sessions -------------------------------------------------------------------


def test_sessions_create_valid_drop():
    s = auth.Sessions("secret")
    token = s.create()
    assert s.valid(token)
    s.drop(token)
    assert not s.valid(token)
    assert not s.valid(None)
    assert not s.valid("forged")


def test_sessions_expiry():
    import time
    s = auth.Sessions("secret")
    token = s.create(ttl=-1)  # already expired
    time.sleep(0.01)
    assert not s.valid(token)
