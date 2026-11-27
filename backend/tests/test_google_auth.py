"""Sign in with Google and the account password rules."""
import time
from urllib.parse import parse_qs, urlparse

import pytest

from core.config import settings
from routes import google_auth
from tests.conftest import register

CLIENT_ID = "123-test.apps.googleusercontent.com"


@pytest.fixture()
def google(monkeypatch):
    """Google switched on, with the token exchange replaced by claims the test controls."""
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", CLIENT_ID)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-secret")
    state = {"claims": {}, "calls": []}

    def fake_exchange(code, verifier):
        state["calls"].append((code, verifier))
        return state["claims"]

    monkeypatch.setattr(google_auth, "exchange_code", fake_exchange)
    return state


def claims(**over):
    base = {"iss": "https://accounts.google.com", "aud": CLIENT_ID, "exp": int(time.time()) + 300,
            "sub": "1098765432100", "email": "Mumbi.K@gmail.com", "email_verified": True, "name": "Mumbi Kamau"}
    return {**base, **over}


def start(client, next_path=None):
    r = client.get("/api/auth/google/start", params={"next": next_path} if next_path else None, follow_redirects=False)
    assert r.status_code == 303, r.text
    return r, parse_qs(urlparse(r.headers["location"]).query)


def finish(client, state, code="4/abc"):
    return client.get("/api/auth/google/callback", params={"state": state, "code": code}, follow_redirects=False)


def test_providers_and_disabled_google(client):
    assert client.get("/api/auth/providers").json() == {"google": False}
    r = client.get("/api/auth/google/start?next=/wallet", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login?error=google_unavailable&next=%2Fwallet"


def test_start_redirects_to_google_with_pkce(client, google):
    assert client.get("/api/auth/providers").json() == {"google": True}
    r, q = start(client, "/checkout/proxy/3")
    assert r.headers["location"].startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert q["client_id"] == [CLIENT_ID] and q["scope"] == ["openid email profile"] and q["code_challenge_method"] == ["S256"]
    assert q["redirect_uri"] == [f"{settings.public_api_base}/api/auth/google/callback"]
    cookie = r.headers["set-cookie"]
    assert "voxline_google=" in cookie and "HttpOnly" in cookie and "Path=/api/auth/google" in cookie


def test_new_customer_signs_up_with_google(client, google):
    google["claims"] = claims()
    _, q = start(client, "/checkout/proxy/3")
    r = finish(client, q["state"][0])
    assert r.status_code == 303 and r.headers["location"] == "/checkout/proxy/3"
    assert google["calls"][0][0] == "4/abc" and len(google["calls"][0][1]) > 40  # PKCE verifier sent along
    me = client.get("/api/auth/me").json()
    assert me["email"] == "mumbi.k@gmail.com" and me["full_name"] == "Mumbi Kamau"
    assert me["google_linked"] is True and me["has_password"] is False
    assert client.get("/api/wallet").status_code == 200
    # Password sign-in can't be used until a password is set; setting one needs no current password.
    assert client.post("/api/auth/login", json={"email": "mumbi.k@gmail.com", "password": "anything1!"}).status_code == 401
    assert client.post("/api/account/password", json={"new_password": "Mlima#2026"}).status_code == 200
    assert client.get("/api/auth/me").json()["has_password"] is True
    assert client.post("/api/account/password", json={"new_password": "Other#2027"}).status_code == 400  # now required


def test_google_links_existing_password_account(client, google):
    register(client, email="ann@example.com")
    client.post("/api/auth/logout")
    client.cookies.clear()
    google["claims"] = claims(email="ANN@example.com", sub="555")
    _, q = start(client)
    r = finish(client, q["state"][0])
    assert r.headers["location"] == "/dashboard"
    me = client.get("/api/auth/me").json()
    assert me["email"] == "ann@example.com" and me["google_linked"] and me["has_password"]
    # A different Google account with the same email is refused.
    client.cookies.clear()
    google["claims"] = claims(email="ann@example.com", sub="999")
    _, q = start(client)
    assert finish(client, q["state"][0]).headers["location"] == "/login?error=google_conflict"


def test_admin_goes_to_console(client, admin_client, google):
    admin_email = admin_client.get("/api/auth/me").json()["email"]
    client.cookies.clear()
    google["claims"] = claims(email=admin_email, sub="777")
    _, q = start(client)
    assert finish(client, q["state"][0]).headers["location"] == "/admin"


@pytest.mark.parametrize("bad, code", [
    ({"email_verified": False}, "google_unverified"),
    ({"aud": "someone-else"}, "google_failed"),
    ({"iss": "https://evil.example"}, "google_failed"),
    ({"exp": int(time.time()) - 3600}, "google_failed"),
])
def test_bad_tokens_are_refused(client, google, bad, code):
    google["claims"] = claims(**bad)
    _, q = start(client, "/wallet")
    r = finish(client, q["state"][0])
    assert r.headers["location"] == f"/login?error={code}&next=%2Fwallet"
    assert client.get("/api/auth/me").status_code == 401


def test_state_must_match_and_cancel(client, google):
    google["claims"] = claims()
    start(client)
    assert finish(client, "forged-state").headers["location"] == "/login?error=google_expired"
    client.cookies.clear()  # no state cookie at all (expired or another browser)
    assert finish(client, "x").headers["location"] == "/login?error=google_expired"
    start(client)
    r = client.get("/api/auth/google/callback?error=access_denied", follow_redirects=False)
    assert r.headers["location"] == "/login?error=google_cancelled"
    assert google["calls"] == []


def test_suspended_account(client, admin_client, google):
    uid = register(client, email="sus@example.com")["user"]["id"]
    assert admin_client.patch(f"/api/admin/users/{uid}", json={"is_active": False}).status_code == 200
    client.cookies.clear()
    google["claims"] = claims(email="sus@example.com", sub="321")
    _, q = start(client)
    assert finish(client, q["state"][0]).headers["location"] == "/login?error=google_suspended"


def test_open_redirect_is_ignored(client, google):
    google["claims"] = claims()
    _, q = start(client, "//evil.example/x")
    assert finish(client, q["state"][0]).headers["location"] == "/dashboard"


@pytest.mark.parametrize("pw, ok", [
    ("ab1!", False),        # too short
    ("abcdef!", False),     # no number
    ("123456!", False),     # no letter
    ("abc123", False),      # no symbol
    ("abc 123", False),     # a space is not a symbol
    ("ab12#c", True),
    ("Nyeri@2026", True),
])
def test_password_rules(client, pw, ok):
    r = client.post("/api/auth/register", json={"email": "pw@example.com", "password": pw, "full_name": "Pw Test"})
    assert (r.status_code == 201) is ok, r.text
    if not ok:
        assert "Password needs" in r.text


def test_token_exchange_request(monkeypatch):
    """The real exchange_code: what is sent to Google's token endpoint and how its answer is read."""
    import httpx
    import jwt as pyjwt

    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", CLIENT_ID)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-secret")
    sent = {}
    id_token = pyjwt.encode(claims(), "google-signs-with-rs256-but-unused-here", algorithm="HS256")

    def fake_post(url, data, timeout):
        sent.update(url=url, **data)
        return httpx.Response(200, json={"id_token": id_token, "access_token": "ya29"})

    monkeypatch.setattr(google_auth.httpx, "post", fake_post)
    assert google_auth.exchange_code("4/code", "verifier-xyz")["email"] == "Mumbi.K@gmail.com"
    assert sent == {"url": "https://oauth2.googleapis.com/token", "code": "4/code", "client_id": CLIENT_ID,
                    "client_secret": "test-secret", "redirect_uri": f"{settings.public_api_base}/api/auth/google/callback",
                    "grant_type": "authorization_code", "code_verifier": "verifier-xyz"}

    monkeypatch.setattr(google_auth.httpx, "post", lambda url, data, timeout: httpx.Response(400, json={"error": "invalid_grant"}))
    with pytest.raises(google_auth.GoogleSignInError) as exc:
        google_auth.exchange_code("4/code", "v")
    assert exc.value.code == "google_failed"
