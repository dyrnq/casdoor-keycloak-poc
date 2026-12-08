#!/usr/bin/env python3
"""End-to-end OAuth2/OIDC authorization-code flow + SSO across two Solon apps (Keycloak).

Verifies:
  1. A first app signs in through the Keycloak login form.
  2. A second app signs in without seeing the login form again (Keycloak SSO session).
  3. Logging out of the first app does not clear the second app's local session.
"""
import http.cookiejar
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

APP1 = os.environ.get("APP_BASE_URL", "http://localhost:8080").rstrip("/")
APP2 = os.environ.get("APP_BASE_URL_2", "http://localhost:9090").rstrip("/")
KEYCLOAK_BASE = os.environ.get("KEYCLOAK_BASE_URL", "http://localhost:8081").rstrip("/")
REALM = os.environ.get("KEYCLOAK_REALM", "poc")
USERNAME = os.environ.get("KEYCLOAK_USERNAME", "poc-user")
PASSWORD = os.environ.get("KEYCLOAK_PASSWORD", "test")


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


def sign_in_with_form(app_jar, kc_jar, app_base):
    authorization = fetch_location(app_jar, app_base + "/login/oauth2/authorization/keycloak")
    status, login_page = get(kc_jar, authorization)
    if status != 200:
        raise SystemExit(f"expected the Keycloak login form, got HTTP {status}")

    match = re.search(r'<form[^>]*action="([^"]+)"', login_page)
    if not match:
        raise SystemExit("could not find the Keycloak login form action")
    login_action = html.unescape(match.group(1))

    form_data = urllib.parse.urlencode({
        "username": USERNAME,
        "password": PASSWORD,
        "credentialId": "",
    }).encode("utf-8")

    callback = fetch_location(
        kc_jar,
        login_action,
        data=form_data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST")
    fetch_location(app_jar, callback)
    return get_json(app_jar, app_base + "/me")


def sign_in_with_sso(app_jar, kc_jar, app_base):
    authorization = fetch_location(app_jar, app_base + "/login/oauth2/authorization/keycloak")
    callback = fetch_location(kc_jar, authorization)
    if not callback.startswith(app_base + "/login/oauth2/code/keycloak"):
        raise SystemExit(f"expected SSO redirect straight to the callback, got: {callback}")
    fetch_location(app_jar, callback)
    return get_json(app_jar, app_base + "/me")


def main():
    wait_for_http(KEYCLOAK_BASE + "/realms/" + REALM)
    wait_for_http(APP1 + "/health")
    wait_for_http(APP2 + "/health")

    kc_jar = make_jar()
    app1_jar = make_jar()
    app2_jar = make_jar()

    status1, me1 = sign_in_with_form(app1_jar, kc_jar, APP1)
    if status1 != 200 or not me1.get("authenticated") or me1.get("provider") != "keycloak":
        raise SystemExit(f"app1 login failed: HTTP {status1} {me1}")

    status2, me2 = sign_in_with_sso(app2_jar, kc_jar, APP2)
    if status2 != 200 or not me2.get("authenticated") or me2.get("provider") != "keycloak":
        raise SystemExit(f"app2 SSO login failed (no login form expected): HTTP {status2} {me2}")

    fetch_location(app1_jar, APP1 + "/logout")
    status1_after, me1_after = get_json(app1_jar, APP1 + "/me")
    status2_after, me2_after = get_json(app2_jar, APP2 + "/me")
    if status1_after != 401 or me1_after.get("authenticated"):
        raise SystemExit(f"app1 logout did not clear its session: HTTP {status1_after} {me1_after}")
    if status2_after != 200 or not me2_after.get("authenticated"):
        raise SystemExit(f"app2 session was unexpectedly cleared: HTTP {status2_after} {me2_after}")

    print(f"OK: Keycloak SSO verified")
    print(f"    app1 ({APP1}): authenticated subject={me1.get('subject')} name={me1.get('name')!r}")
    print(f"    app2 ({APP2}): authenticated subject={me2.get('subject')} without a second login form")
    print(f"    logout isolation: app1={status1_after} app2={status2_after}")


if __name__ == "__main__":
    main()
