#!/usr/bin/env python3
"""End-to-end OAuth2/OIDC authorization-code flow + SSO across two Solon apps (Casdoor).

Verifies:
  1. A first app signs in with Casdoor credentials.
  2. A second app signs in without entering credentials again (Casdoor SSO session).
  3. Logging out of the first app does not clear the second app's local session.
"""
import http.cookiejar
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

APP1 = os.environ.get("APP_BASE_URL", "http://localhost:8080").rstrip("/")
APP2 = os.environ.get("APP_BASE_URL_2", "http://localhost:9090").rstrip("/")
CASDOOR_BASE = os.environ.get("CASDOOR_BASE_URL", "http://localhost:8000").rstrip("/")
CLIENT_ID = os.environ.get("CASDOOR_CLIENT_ID", "poc-client")
APPLICATION = os.environ.get("CASDOOR_APPLICATION", "app-poc")
ORGANIZATION = os.environ.get("CASDOOR_ORGANIZATION", "built-in")
USERNAME = os.environ.get("CASDOOR_USERNAME", "admin")
PASSWORD = os.environ.get("CASDOOR_PASSWORD", "123")


class LocalhostCookiePolicy(http.cookiejar.DefaultCookiePolicy):
    def return_ok_secure(self, cookie, request):
        return True


def make_jar():
    return http.cookiejar.CookieJar(policy=LocalhostCookiePolicy())


def opener_for(jar):
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


class RedirectCapture(urllib.request.HTTPRedirectHandler):
    def __init__(self):
        super().__init__()
        self.location = None

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.location = newurl
        return None


def fetch_location(jar, url, data=None, headers=None, method=None, timeout=20):
    capture = RedirectCapture()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar), capture)
    request = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        opener.open(request, timeout=timeout)
    except urllib.error.HTTPError:
        pass
    except urllib.error.URLError as exc:
        raise SystemExit(f"request failed: {url}: {exc}")
    if capture.location is None:
        raise SystemExit(f"expected a redirect from: {url}")
    return capture.location


def get(jar, url, timeout=20):
    opener = opener_for(jar)
    request = urllib.request.Request(url)
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")


def get_json(jar, url):
    status, body = get(jar, url)
    return status, json.loads(body)


def wait_for_http(url, timeout=180):
    deadline = time.time() + timeout
    last_error = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as response:
                if response.status < 500:
                    return
        except Exception as exc:  # noqa: BLE001 - retry loop
            last_error = exc
        time.sleep(2)
    raise SystemExit(f"timed out waiting for {url}: {last_error}")


def casdoor_code(idp_jar, state, nonce, redirect_uri, scope, with_credentials):
    login_url = CASDOOR_BASE + "/api/login?" + urllib.parse.urlencode({
        "clientId": CLIENT_ID,
        "responseType": "code",
        "redirectUri": redirect_uri,
        "type": "code",
        "scope": scope,
        "state": state,
        "nonce": nonce,
        "code_challenge_method": "",
        "code_challenge": "",
    })
    body = {
        "type": "code",
        "application": APPLICATION,
        "organization": ORGANIZATION,
    }
    if with_credentials:
        body["username"] = USERNAME
        body["password"] = PASSWORD

    request = urllib.request.Request(
        login_url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept-Language": "en"},
        method="POST")
    with opener_for(idp_jar).open(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))

    if payload.get("status") != "ok" or not payload.get("data"):
        raise SystemExit(f"Casdoor login failed: {payload}")
    return payload["data"]


def sign_in(app_jar, idp_jar, app_base, with_credentials):
    authorization = fetch_location(app_jar, app_base + "/login/oauth2/authorization/casdoor")
    params = urllib.parse.parse_qs(urllib.parse.urlparse(authorization).query)
    state = params["state"][0]
    nonce = params["nonce"][0]
    redirect_uri = params["redirect_uri"][0]
    scope = params.get("scope", ["openid profile email"])[0]

    code = casdoor_code(idp_jar, state, nonce, redirect_uri, scope, with_credentials)
    callback = (app_base + "/login/oauth2/code/casdoor?"
                + urllib.parse.urlencode({"code": code, "state": state, "iss": CASDOOR_BASE}))
    fetch_location(app_jar, callback)
    return get_json(app_jar, app_base + "/me")


def main():
    wait_for_http(CASDOOR_BASE + "/api/health")
    wait_for_http(APP1 + "/health")
    wait_for_http(APP2 + "/health")

    idp_jar = make_jar()
    app1_jar = make_jar()
    app2_jar = make_jar()

    status1, me1 = sign_in(app1_jar, idp_jar, APP1, with_credentials=True)
    if status1 != 200 or not me1.get("authenticated") or me1.get("provider") != "casdoor":
        raise SystemExit(f"app1 login failed: HTTP {status1} {me1}")

    status2, me2 = sign_in(app2_jar, idp_jar, APP2, with_credentials=False)
    if status2 != 200 or not me2.get("authenticated") or me2.get("provider") != "casdoor":
        raise SystemExit(f"app2 SSO login failed (no credential re-prompt expected): HTTP {status2} {me2}")

    fetch_location(app1_jar, APP1 + "/logout")
    status1_after, me1_after = get_json(app1_jar, APP1 + "/me")
    status2_after, me2_after = get_json(app2_jar, APP2 + "/me")
    if status1_after != 401 or me1_after.get("authenticated"):
        raise SystemExit(f"app1 logout did not clear its session: HTTP {status1_after} {me1_after}")
    if status2_after != 200 or not me2_after.get("authenticated"):
        raise SystemExit(f"app2 session was unexpectedly cleared: HTTP {status2_after} {me2_after}")

    print(f"OK: Casdoor SSO verified")
    print(f"    app1 ({APP1}): authenticated subject={me1.get('subject')} name={me1.get('name')!r}")
    print(f"    app2 ({APP2}): authenticated subject={me2.get('subject')} without re-entering credentials")
    print(f"    logout isolation: app1={status1_after} app2={status2_after}")


if __name__ == "__main__":
    main()
