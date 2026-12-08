# casdoor-keycloak-poc

An OAuth2 / OIDC relying-party POC built with [Solon](https://solon.noear.org/) (OpenSolon) that verifies the authorization-code login flow and **single sign-on (SSO)** against two identity providers independently: **Casdoor** and **Keycloak**. The verification approach is the same as the sibling `cas-poc`: each GitHub Actions workflow starts an IdP with Docker, then drives the browser-equivalent flow against **two** Solon app instances.

## Tech Stack

- Java 21
- Maven 3.9+
- Solon 4.2.0 (`org.noear:solon-web`)
- OAuth2 / OIDC authorization-code flow (hand-written lightweight client using the JDK `HttpClient`)
- Casdoor: `casbin/casdoor-all-in-one`
- Keycloak: `quay.io/keycloak/keycloak:26.0` (`start-dev --import-realm`)

## What "SSO" Means Here

Two independent Solon apps run side by side (default `8080` and `9090`) and share the same IdP:

1. Sign in through app 1; the IdP establishes its own SSO session.
2. Open app 2; the IdP recognizes the existing SSO session and issues a new authorization code **without showing the credential form again**.
3. Each app still issues and validates its own token/callback and keeps its own local session.
4. Logging out of app 1 clears only app 1's local session; app 2 stays signed in.

## Flow

1. The browser opens `/login/oauth2/authorization/{provider}`; the app generates `state` / `nonce` and redirects (302) to the IdP authorization endpoint.
2. The user signs in at the IdP.
3. The IdP redirects back to `/login/oauth2/code/{provider}` with `code` / `state`.
4. The app validates `state`, exchanges `code` for `access_token` / `id_token` at the token endpoint, validates `nonce`, then calls the userinfo endpoint.
5. User information is stored in the Solon session and the browser is redirected to the home page; `/me` returns the current session as JSON.

## Project Layout

- `src/main/java/com/example/oidcpoc/`: application code
  - `App.java`: entry point
  - `OidcController.java`: authorization start, callback, logout
  - `OidcClient.java`: token exchange and userinfo fetch
  - `OidcProviders.java`: loads both IdP configurations from `app.yml`
  - `HomeController.java`: home page, `/me`, `/health`
- `src/main/resources/app.yml`: application and IdP configuration (environment-variable overridable)
- `docker/casdoor/init_data.json`: Casdoor seed data (client `poc-client` + two redirect URIs)
- `docker/keycloak/realm-export.json`: Keycloak realm `poc` (client `poc-client` + two redirect URIs + user `poc-user`)
- `scripts/e2e_casdoor.py`, `scripts/e2e_keycloak.py`: end-to-end authorization-code + SSO scripts
- `.github/workflows/casdoor-poc.yml`, `.github/workflows/keycloak-poc.yml`: two independent GitHub Actions verification workflows

## Run Locally

```bash
# 1. Build (produces the executable fat jar: target/app.jar)
mvn package

# 2. Start Casdoor (port 8000)
docker run -d --name casdoor -p 8000:8000 \
  -e driverName=sqlite \
  -e dataSourceName='file:casdoor.db?cache=shared' \
  -e initDataFile=/init_data.json \
  -e initAdminPassword=123 \
  -v "$PWD/docker/casdoor/init_data.json:/init_data.json:ro" \
  casbin/casdoor-all-in-one

# 3. Start Keycloak (port 8081)
docker run -d --name keycloak -p 8081:8080 \
  -e KC_BOOTSTRAP_ADMIN_USERNAME=admin \
  -e KC_BOOTSTRAP_ADMIN_PASSWORD=admin \
  -v "$PWD/docker/keycloak/realm-export.json:/opt/keycloak/data/import/realm-export.json:ro" \
  quay.io/keycloak/keycloak:26.0 start-dev --import-realm

# 4. Start app 1 (port 8080) and app 2 (port 9090) with distinct session cookies
SERVER_PORT=8080 APP_BASE_URL=http://localhost:8080 SESSION_COOKIE_NAME=SOLONID_1 \
  java -jar target/app.jar > /tmp/app1.log 2>&1 &

SERVER_PORT=9090 APP_BASE_URL=http://localhost:9090 SESSION_COOKIE_NAME=SOLONID_2 \
  java -jar target/app.jar > /tmp/app2.log 2>&1 &

# 5. End-to-end + SSO verification
APP_BASE_URL=http://localhost:8080 APP_BASE_URL_2=http://localhost:9090 \
  python3 scripts/e2e_casdoor.py

APP_BASE_URL=http://localhost:8080 APP_BASE_URL_2=http://localhost:9090 \
  python3 scripts/e2e_keycloak.py
```

Open `http://localhost:8080/` or `http://localhost:9090/` in a browser to try it manually.

### Test Accounts

- Casdoor: `built-in/admin` (username `admin`), password `123`
- Keycloak: `poc-user`, password `test`

### When Ports Are Already Taken

If `8000` / `8080` / `8081` / `9090` are occupied locally, use environment variables to pick other ports, for example:

```bash
SERVER_PORT=19080 APP_BASE_URL=http://localhost:19080 SESSION_COOKIE_NAME=SOLONID_1 \
CASDOOR_AUTHORIZATION_URI=http://localhost:19000/login/oauth/authorize \
CASDOOR_TOKEN_URI=http://localhost:19000/api/login/oauth/access_token \
CASDOOR_USERINFO_URI=http://localhost:19000/api/userinfo \
KEYCLOAK_AUTHORIZATION_URI=http://localhost:19081/realms/poc/protocol/openid-connect/auth \
KEYCLOAK_TOKEN_URI=http://localhost:19081/realms/poc/protocol/openid-connect/token \
KEYCLOAK_USERINFO_URI=http://localhost:19081/realms/poc/protocol/openid-connect/userinfo \
java -jar target/app.jar
```

Also update the redirect URIs in `docker/casdoor/init_data.json` and `docker/keycloak/realm-export.json` to match both app base URLs, and point the E2E scripts at the new ports with `APP_BASE_URL`, `APP_BASE_URL_2`, `CASDOOR_BASE_URL`, and `KEYCLOAK_BASE_URL`.

## Configuration

All settings live in `src/main/resources/app.yml` and support `${ENV_NAME:default}` environment-variable overrides:

| Environment variable | Default | Description |
| --- | --- | --- |
| `SERVER_PORT` | `8080` | Application listen port |
| `APP_BASE_URL` | `http://localhost:8080` | Public base URL (used to build callback URIs) |
| `APP_BASE_URL_2` | `http://localhost:9090` | Second app base URL, used by the E2E scripts |
| `SESSION_COOKIE_NAME` | `SOLONID` | Session cookie name; give each app a unique value on the same host |
| `CASDOOR_ENABLED` / `KEYCLOAK_ENABLED` | `true` | Whether the IdP is enabled |
| `CASDOOR_CLIENT_ID` / `KEYCLOAK_CLIENT_ID` | `poc-client` | Client ID |
| `CASDOOR_CLIENT_SECRET` / `KEYCLOAK_CLIENT_SECRET` | `poc-secret` | Client secret |
| `CASDOOR_AUTHORIZATION_URI` / `TOKEN_URI` / `USERINFO_URI` | see `app.yml` | Casdoor endpoints |
| `KEYCLOAK_AUTHORIZATION_URI` / `TOKEN_URI` / `USERINFO_URI` | see `app.yml` | Keycloak endpoints |

## GitHub Actions Verification

Two independent workflows, each verifying one IdP end-to-end including SSO:

- **Casdoor POC** (`.github/workflows/casdoor-poc.yml`): starts the Casdoor container → `mvn package` → starts two app instances (`8080` and `9090`) → `scripts/e2e_casdoor.py`.
- **Keycloak POC** (`.github/workflows/keycloak-poc.yml`): starts the Keycloak container → `mvn package` → starts two app instances (`8080` and `9090`) → `scripts/e2e_keycloak.py`.

Each E2E script verifies:

- App 1 signs in with credentials and `/me` returns `authenticated: true` with the correct `provider`.
- App 2 signs in **without** entering credentials again (Casdoor SSO session / Keycloak missing login form), proving SSO.
- Logging out of app 1 clears app 1's session but leaves app 2's session intact.

Any failed step fails the workflow, which then dumps the container and app logs.

## High Availability (HA)

A separate Compose file, `docker-compose.ha.yml`, runs each IdP with shared state and two replicas behind an nginx load balancer:

| Stack | Components | Shared state | Replica host ports |
| --- | --- | --- | --- |
| Casdoor | `casdoor-mysql` + `casdoor-redis` + `casdoor-1` / `casdoor-2` + `casdoor-lb` | MySQL database + Redis sessions | `8011`, `8012` |
| Keycloak | `keycloak-postgres` + `keycloak-1` / `keycloak-2` + `keycloak-lb` | PostgreSQL database + embedded Infinispan (custom TCPPING stack) | HTTP `8091`/`8092`, management `8191`/`8192` |

Load balancers: Casdoor `http://localhost:8000`, Keycloak `http://localhost:8081`.

### Start the HA stack

```bash
docker compose -f docker-compose.ha.yml up -d
```

Start only one stack by naming its services, for example `docker compose -f docker-compose.ha.yml up -d casdoor-mysql casdoor-redis casdoor-1 casdoor-2 casdoor-lb`.

### Verify HA

Build the app, start the two Solon app instances (ports `8080` / `9090`), then run:

```bash
python3 scripts/e2e_ha.py
```

`scripts/e2e_ha.py` first checks every replica's health endpoint, then runs the regular `scripts/e2e_casdoor.py` and `scripts/e2e_keycloak.py` through the load balancers. With nginx round-robin, the first login and the second SSO login can be served by different replicas, proving the shared state works across replicas.

### HA notes

- Casdoor replicas share one MySQL database and one Redis (`redisEndpoint`) so the SSO session survives on either replica.
- Keycloak replicas share one PostgreSQL database and form an embedded Infinispan cluster (`KC_CACHE=ispn`, `KC_CACHE_STACK=tcpping`). `docker/keycloak/cache-ispn.xml` defines the `tcpping` JGroups stack, which discovers peers through static `TCPPING` hostnames instead of multicast, and is loaded via `KC_CACHE_CONFIG_FILE=cache-ispn.xml`.
- `keycloak-1` imports the realm (`--import-realm`); `keycloak-2` starts after `keycloak-1` is healthy and reuses the imported realm.
- Keycloak runs in production mode (`start`) with `--health-enabled=true`, so `/health/live` and `/health/ready` are served from the management port `9000`; HTTP is enabled explicitly (`--http-enabled=true`) and hostname checks are relaxed (`--hostname-strict=false`) for this POC.
- Replica host ports are exposed only so the HA script can probe each replica directly: Casdoor `8011`/`8012` (HTTP) and Keycloak `8091`/`8092` (HTTP) plus `8191`/`8192` (management). Apps should talk to the load-balancer ports (`8000`, `8081`).
- Database and session data persist in the named volumes `casdoor-mysql-data`, `casdoor-redis-data`, and `keycloak-postgres-data`.

## Notes

- This is a POC: `id_token` is only checked for `nonce`, and **the signature is not verified**. Production use should add full OIDC validation (JWKS, `iss` / `aud` / `exp`, etc.).
- Casdoor's login API uses the `type` field to distinguish a plain login (`login`) from the authorization-code flow (`code`); `enableSigninSession` is set to `true` so Casdoor maintains an SSO session for the second app.
- In `start-dev` mode Keycloak marks cookies such as `AUTH_SESSION_ID` as `Secure`, so the local scripts relax the cookie `Secure` policy for HTTP debugging. This is POC-only.
