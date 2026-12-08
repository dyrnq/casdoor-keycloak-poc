#!/usr/bin/env python3
"""High-availability verification for the Casdoor and Keycloak containers.

Verifies:
  1. Every IdP replica answers its own health endpoint.
  2. Each load balancer is reachable.
  3. The regular SSO E2E flows still pass through the load balancer, so
     login/SSO keeps working when requests are spread across replicas.

For Casdoor the replica URL points at the main HTTP port (health is served
from /api/health). For Keycloak the replica URL points at the management port
9000, where /health/live and /health/ready are exposed.
"""
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

CASDOOR_REPLICAS = [
    url.rstrip("/")
    for url in os.environ.get("CASDOOR_REPLICAS", "http://localhost:8011,http://localhost:8012").split(",")
    if url
]
KEYCLOAK_REPLICAS = [
    url.rstrip("/")
    for url in os.environ.get("KEYCLOAK_REPLICAS", "http://localhost:8191,http://localhost:8192").split(",")
    if url
]
CASDOOR_BASE = os.environ.get("CASDOOR_BASE_URL", "http://localhost:8000").rstrip("/")
KEYCLOAK_BASE = os.environ.get("KEYCLOAK_BASE_URL", "http://localhost:8081").rstrip("/")
KEYCLOAK_REALM = os.environ.get("KEYCLOAK_REALM", "poc")


def wait_for_http(url, timeout=180):
    deadline = time.time() + timeout
    last_error = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as response:
                if 200 <= response.status < 300:
                    return
        except Exception as exc:  # noqa: BLE001 - retry loop
            last_error = exc
        time.sleep(2)
    raise SystemExit(f"timed out waiting for {url}: {last_error}")


def check(url, label):
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            status = response.status
    except Exception as exc:  # noqa: BLE001 - report and exit
        raise SystemExit(f"{label} failed: {url}: {exc}") from exc
    if status != 200:
        raise SystemExit(f"{label} returned HTTP {status}: {url}")
    print(f"  OK  {label:28s} {url}")


def main():
    print("Checking Casdoor replicas and load balancer:")
    for replica in CASDOOR_REPLICAS:
        wait_for_http(replica + "/api/health")
        check(replica + "/api/health", "casdoor replica health")
    check(CASDOOR_BASE + "/api/health", "casdoor LB health")

    print("Checking Keycloak replicas and load balancer:")
    for replica in KEYCLOAK_REPLICAS:
        wait_for_http(replica + "/health/ready")
        check(replica + "/health/live", "keycloak replica liveness")
        check(replica + "/health/ready", "keycloak replica readiness")
    wait_for_http(KEYCLOAK_BASE + "/realms/" + KEYCLOAK_REALM)
    check(KEYCLOAK_BASE + "/realms/" + KEYCLOAK_REALM, "keycloak LB realm")

    print("Running SSO E2E flows through the load balancers:")
    env = dict(os.environ)
    env["CASDOOR_BASE_URL"] = CASDOOR_BASE
    env["KEYCLOAK_BASE_URL"] = KEYCLOAK_BASE
    subprocess.run([sys.executable, os.path.join(SCRIPT_DIR, "e2e_casdoor.py")], env=env, check=True)
    subprocess.run([sys.executable, os.path.join(SCRIPT_DIR, "e2e_keycloak.py")], env=env, check=True)

    print("OK: HA topology verified (replicas healthy, SSO works through the load balancer)")


if __name__ == "__main__":
    main()
