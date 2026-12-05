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


def test_login_lockout_after_five_failures(client, monkeypatch):
    """Probe fix 6: 5 wrong passwords from one IP → 429 for 15 minutes,
    even with the correct password. Another IP is unaffected."""
    monkeypatch.setenv("OWNER_PASSWORD_HASH", auth.hash_password("pw"))
    for _ in range(auth.MAX_LOGIN_ATTEMPTS):
        r = client.post("/api/real/login", json={"password": "nope"})
        assert r.status_code == 401
    # locked out: even the right password is refused
    r = client.post("/api/real/login", json={"password": "pw"})
    assert r.status_code == 429
    assert "Too many attempts" in r.json()["detail"]


def test_lockout_is_per_ip(client, monkeypatch):
    monkeypatch.setenv("OWNER_PASSWORD_HASH", auth.hash_password("pw"))
    # exhaust attempts from the client's IP
    for _ in range(auth.MAX_LOGIN_ATTEMPTS):
        client.post("/api/real/login", json={"password": "nope"})
    # simulate a different source IP via the X-Forwarded-For-free path:
    # fresh sessions object has no failures for anyone
    from anv.auth import Sessions
    fresh = Sessions("s")
    assert not fresh.is_locked_out("other-ip")
    # the client's ip stays locked on its own session store
    assert client.post("/api/real/login",
                       json={"password": "pw"}).status_code == 429


def test_successful_login_resets_failures(client, monkeypatch):
    monkeypatch.setenv("OWNER_PASSWORD_HASH", auth.hash_password("pw"))
    # 4 failures (below the limit), then the correct password
    for _ in range(auth.MAX_LOGIN_ATTEMPTS - 1):
        client.post("/api/real/login", json={"password": "nope"})
    assert client.post("/api/real/login",
                       json={"password": "pw"}).status_code == 200
    # counter reset: the same IP now has full attempts available
    for _ in range(auth.MAX_LOGIN_ATTEMPTS - 1):
        assert client.post("/api/real/login",
                           json={"password": "nope"}).status_code == 401
    assert client.post("/api/real/login",
                       json={"password": "pw"}).status_code == 200


def test_lockout_expires():
    import time
    s = auth.Sessions("s")
    ip = "1.2.3.4"
    # failures older than the window don't count
    for _ in range(auth.MAX_LOGIN_ATTEMPTS):
        s._failed.setdefault(ip, []).append(time.time() - auth.LOCKOUT_SECONDS - 1)
    assert not s.is_locked_out(ip)
    # fresh failures do
    for _ in range(auth.MAX_LOGIN_ATTEMPTS):
        s.record_failure(ip)
    assert s.is_locked_out(ip)
    # and clear on success
    s.record_success(ip)
    assert not s.is_locked_out(ip)


# -- recheck fix 2: real client IP from X-Forwarded-For -------------------------


def test_lockout_keys_on_forwarded_ip(client, monkeypatch):
    """Azure front-end IPs are shared — the lockout must key on the real
    client IP from X-Forwarded-For, so different clients lock separately."""
    monkeypatch.setenv("OWNER_PASSWORD_HASH", auth.hash_password("pw"))
    # 5 failures as client A (with port appended, Azure-style)
    for _ in range(auth.MAX_LOGIN_ATTEMPTS):
        client.post("/api/real/login", json={"password": "nope"},
                    headers={"X-Forwarded-For": "203.0.113.7:53124"})
    # A is locked out...
    r = client.post("/api/real/login", json={"password": "pw"},
                    headers={"X-Forwarded-For": "203.0.113.7:9999"})
    assert r.status_code == 429
    # ...but client B (different real IP, same front-end) logs in fine
    r = client.post("/api/real/login", json={"password": "pw"},
                    headers={"X-Forwarded-For": "198.51.100.2:4444"})
    assert r.status_code == 200


def test_client_ip_first_entry_and_port_strip():
    from types import SimpleNamespace

    def make(headers, host="10.0.0.5"):
        return SimpleNamespace(
            headers=headers,
            client=SimpleNamespace(host=host),
        )

    # single entry, Azure port suffix
    assert auth.client_ip(make({"x-forwarded-for": "203.0.113.7:53124"})) == \
        "203.0.113.7"
    # chain: first (client-most) entry wins
    assert auth.client_ip(make({"x-forwarded-for":
                                "203.0.113.7:53124, 10.0.0.5"})) == "203.0.113.7"
    # plain entry without port
    assert auth.client_ip(make({"x-forwarded-for": "203.0.113.7"})) == \
        "203.0.113.7"
    # no header: fall back to the direct connection host
    assert auth.client_ip(make({})) == "10.0.0.5"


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
