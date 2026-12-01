# Optional SSO: Bearings, NetBox, FlowIntel and RT

Implemented first increment: OIDC authorization-code sign-in for Bearings and the bundled NetBox, with a shared optional Keycloak lab. Login uses PKCE S256, signed RS256 ID tokens, issuer/audience/expiry/nonce checks and explicit issuer+subject account bindings. Application roles remain local. The combined lab also supports FlowIntel for the explicitly linked CIRCL human account. An [RT/RTIR deployment bundle](rt-sso.md) configures the same provider at an existing RT Apache execution boundary; the optional [RT 5 reference lab](rt-lab.md) also provides a running server, scoped queues and automatic client setup.

## Start the synthetic lab

```sh
git pull
python3 scripts/dev.py up --sso --flowintel --rt
python3 scripts/dev.py trust
python3 scripts/dev.py credentials
python3 scripts/dev.py sso-smoke
```

The starter remembers `--sso` for later `up`, `down`, `status`, `manage` and smoke calls. `--no-sso` stops the optional IdP and retains its data; local Bearings/NetBox authentication remains available. With both `--sso --flowintel`, the starter automatically adds and verifies FlowIntel's separate OIDC client and explicit CIRCL account binding, including in a retained realm created before this increment. Omitting `--flowintel` on a fresh lab starts Bearings/NetBox only. External NetBox mode never provisions or rewrites an external installation; configure its identity integration separately.

The browser issuer is **https://localhost:9444/realms/bearings-lab**, Bearings SSO uses **https://localhost:9441/**, NetBox **8443**. Port **8000** remains an HTTP development listener, not an HTTPS endpoint. Trust the public lab CA exported by `trust` in your OS/browser before signing in. The gateway reuses the NetBox lab certificate and verifies backchannel TLS; there is no disabled-verification option. Existing legacy lab CA certificates gain the key-usage extension required by Python 3.14, with the existing CA private/public key retained. Re-export the public certificate after updating. No private CA key is exported.

In Bearings choose **Sign in with SSO** and enter the generated demo password once as `company-admin` or `circl-analyst`. Then open NetBox, choose its **OpenID Connect** sign-in button: the same IdP session signs you in without another password prompt. Each application has its own session and client secret. As `circl-analyst`, also open FlowIntel at **https://localhost:9443/account/login** and choose the prominent **Sign in with SSO** button: the existing IdP session signs in to the existing CIRCL case-workflow account. Company and unassigned demo identities are intentionally denied there.

- Bearings maps to the **existing** local company/CIRCL accounts and preserves their memberships, operator policies, passwords and privilege flags.
- NetBox uses separate `sso-company-admin` / `sso-circl-analyst` human accounts. The company demo has read-only inventory access to the RW lab tenant; CIRCL's demo can read both synthetic tenants. These permissions are explicit NetBox object permissions; the humans do not inherit API service-account keys or write capability.
- `unassigned-demo` exists only in Keycloak to test default denial. Its valid IdP login cannot create an application account or grant access.
- `platform-admin` and `netbox-admin` remain separately managed local emergency accounts; no IdP identity is assigned to them by the fixture.

Keycloak **26.8.1** runs as a local-only development service with a separate persistent H2 data volume, private import/client/bootstrap inputs and a 768 MiB container limit. Realm imports skip existing realms. Password/role changes in a retained realm are preserved. This profile is not a production IdP deployment; use a managed IdP with its own database, backups, availability and MFA policy. Allow additional Docker memory/disk beyond the existing NetBox/FlowIntel lab; 8 GB of Docker memory is recommended without RT, or about 10 GB with all optional services.

## Use an operator-managed OIDC provider

Bearings supports one configured issuer per installation. Keycloak can broker additional company identity providers. Configure the following server-side values using your approved provider's metadata, with separate client credentials for each application:

```dotenv
BEARINGS_SSO_ENABLED=1
OIDC_ISSUER=https://idp.example.org/realms/example
OIDC_CLIENT_ID=bearings
# OIDC_CLIENT_SECRET belongs in private runtime secret storage, never Git.
OIDC_AUTHORIZATION_URL=https://idp.example.org/realms/example/protocol/openid-connect/auth
OIDC_TOKEN_URL=https://idp.example.org/realms/example/protocol/openid-connect/token
OIDC_USERINFO_URL=https://idp.example.org/realms/example/protocol/openid-connect/userinfo
OIDC_JWKS_URL=https://idp.example.org/realms/example/protocol/openid-connect/certs
OIDC_SESSION_SECONDS=1800
```

The explicit endpoints are Keycloak examples; other OIDC providers can supply different approved HTTPS paths. Runtime requests use only configured endpoints, reject redirects and bound responses to 1 MB with a ten-second timeout. Optional `OIDC_CA_BUNDLE` selects an approved CA file; TLS verification remains enabled. Production callbacks use HTTPS. Register the exact Bearings `/oauth/complete/oidc/` URL; no wildcard redirects, implicit flow or password grant is needed. The bundled lab uses exact HTTPS callbacks on the configured workspace port, including for logins initiated from its HTTP development entry. Enabling the bundled profile overrides its app endpoints with guarded lab settings; it does not change external IdP configuration.

A platform administrator explicitly links a verified immutable subject to an existing local account:

```sh
uv run python manage.py link_oidc_identity --actor existing-platform-admin --username existing-user --subject IMMUTABLE-IDP-SUBJECT
```

Email, preferred username and group claims do not link accounts or grant roles. The stored identity hashes both issuer and subject, so changing providers cannot reuse another issuer's subject. The command refuses reassignment to another local account and audits changes. It changes no password, company membership, staff/superuser flag or CIRCL group. Revocation is explicit:

```sh
uv run python manage.py link_oidc_identity --actor existing-platform-admin --username existing-user --subject IMMUTABLE-IDP-SUBJECT --revoke
```

Revocation leaves a disabled binding; the lab bootstrap preserves it. A later explicit relink rotates the binding generation, so old Bearings sessions cannot become valid again. Bearings checks the binding/account on each request and enforces an absolute configured SSO session lifetime, default 30 minutes. Local account deactivation and membership changes apply through the existing authorization rules. IdP-side revocation without backchannel notifications takes effect at reauthentication; automatic account synchronization is not implemented.

### Session continuity during updates

Bearings stores browser sessions in its application database. A normal web
worker restart with the same database, hostname and Django signing key
preserves a still-valid session. The absolute OIDC lifetime continues to run
during an update. Use the same `/etc/bearings/bearings.env` during code upgrades.

To inspect the deployment's session policy without printing any secrets:

```sh
cd /opt/bearings
./deploy/ubuntu24/manage.py shell -c 'from django.conf import settings; print("SSO enabled:", settings.SSO_ENABLED); print("SSO maximum seconds:", settings.SSO_SESSION_SECONDS); print("Session engine:", settings.SESSION_ENGINE)'
```

If a freshly issued session is lost across a short restart, compare the
deployment's database, signing key source, cookie settings, and public hostname
before and after the upgrade. Inspect the browser's redirect chain to
distinguish a Bearings sign-in page from a credential prompt at the identity
provider. Do not copy cookies or callback query strings into a support report.

For an independently operated NetBox, configure its supported OIDC backend, a distinct client and explicit local permission/identity mapping through its operator. The bundled example uses the same approved backend module, an issuer+subject-derived `UserSocialAuth` UID and a pipeline without user creation, email association, role claims or token persistence. Its read permissions and existing account/permission changes are preserved on restart. Bindings can be disabled in their local metadata or the account disabled; NetBox uses its own session policy with a 30-minute verification limit. Production NetBox versions/extensions require separate compatibility and revocation acceptance.

## Sign-out, MFA and recovery boundaries

**Sign out here** closes the current Bearings session. It leaves the IdP and other application sessions active; choosing SSO again can sign in without another prompt. Global/frontchannel/backchannel logout, cross-application session termination, SCIM and automated group provisioning are separate work. Close/sign out of the IdP as well when changing users on a shared browser.

MFA is controlled by the IdP. Existing local passwords are preserved, so enabling SSO alone does not make MFA mandatory for those local logins. After testing SSO, operators can separately restrict participant password access while retaining audited emergency accounts. An IdP outage does not remove local accounts or data. API connectors continue using their own scoped server-side credentials.

The pinned FlowIntel build uses an adapter with signed JWT verification, fixed verified HTTPS backchannels, S256 PKCE, nonce/state, POST/CSRF initiation, session-ID regeneration and exact issuer/subject bindings. Its upstream native Keycloak switch remains off. The adapter creates no users and changes no roles, organization, password or API key on sign-in. Only the existing synthetic CIRCL human is linked; the API bridge and local platform administrator are not. Bindings live in a separate `bearings_oidc_binding` table in the FlowIntel database, without modifying upstream tables or migration history. Local account deletion and binding revocation invalidate SSO access; the upstream account model has no independent active flag.

The Docker operator can inspect or explicitly revoke/re-enable the synthetic binding:

```sh
python3 scripts/dev.py flowintel-sso status
python3 scripts/dev.py flowintel-sso revoke
python3 scripts/dev.py flowintel-sso enable
```

Each explicit change rotates the session generation. Startup preserves a revoked binding, and old sessions cannot revive after re-enabling it. FlowIntel SSO sessions have an absolute 30-minute lifetime. Turning off the profile invalidates SSO sessions while retaining local logins and data. Removing an IdP account alone takes effect at reauthentication; shared logout and backchannel revocation remain separate work. The SSO login adapter targets the pinned bundled FlowIntel build; independently installed FlowIntel needs its operator to install/review this adapter and credentials.

The one-off client provisioner alone can read the lab IdP bootstrap credential; running applications do not receive that administrator credential. Existing disabled clients, users and passwords are preserved. A differing retained callback, client policy or secret fails startup without rewriting either side. If the lab IdP administrator password has been deliberately rotated, update its private provisioner input through the operator rather than resetting the realm. Do not copy this lab provisioning credential into a production application.

RT/RTIR uses the [generated Apache/RT deployment bundle](rt-sso.md), with its own client and immutable subject map, without changing queue permissions or enabling user creation. The existing RT installation requires its operator's acceptance; external instances are not provisioned by `up`. For a self-contained local reference, add `--rt` and follow the [RT lab guide](rt-lab.md).

The guarded `sso-smoke` uses Python's standard library, private generated credentials in memory and normal CA/hostname verification. It exercises the real IdP/code exchange, a single company password prompt across both apps, permitted/foreign NetBox inventory and unapproved identity denial, plus CIRCL FlowIntel sign-in and company denial when enabled; it prints no secrets or callback URLs. See [validation](../validation.md).

## Synthetic login view

![Bearings optional SSO and local sign-in](../images/sso-login.png)

The optional [native RTIR lab](rtir-lab.md) uses `up --sso --flowintel --rtir` and the existing RT OIDC boundary. CIRCL can coordinate Incidents and Investigations; company RT identities keep their ordinary private queues without RTIR access.

## FlowIntel still shows a password login

Update and explicitly enable both profiles (including a previously installed lab):

```sh
git pull
python3 scripts/dev.py up --sso --flowintel --rtir
python3 scripts/dev.py flowintel-sso status
python3 scripts/dev.py sso-smoke
```

Open **https://localhost:9443/account/login**. The primary blue SSO card appears above the expandable **Local account / administrator recovery** form. Use **circl-analyst** at Keycloak; an existing session for that account avoids a second password prompt. A local Bearings `platform-admin` login does not establish a Keycloak session. If Keycloak already has a company identity signed in, sign out there before switching to CIRCL; company accounts have no access to the shared CIRCL FlowIntel workspace.

Earlier adapters rendered a light SSO button on the light page background, making it difficult to see. Also, Compose does not reload bind-mounted Python changes in existing Gunicorn processes. The starter now restarts FlowIntel on each explicit `up` and waits for health before returning. It reports whether shared sign-in is enabled. It preserves existing users, passwords, client policies and revoked bindings. A reported revoked binding needs an explicit operator decision; startup does not re-enable it.

The upstream `KEYCLOAK_ENABLED=False` setting is intentional: the Bearings adapter handles OIDC. Turning on FlowIntel's separate native switch is not required. For independently installed FlowIntel, this bundled adapter is not installed by the starter.

## Connected application canvas

The SSO lab now starts a verified HTTPS Bearings entry at **https://localhost:9441/applications/** automatically. Use **Applications** to choose visible NetBox, FlowIntel or RT/RTIR connections; authenticate in a top-level tab, then show the native interface inside the Bearings frame. Existing application permissions and separate recovery/session boundaries remain intact. The starter supports `BEARINGS_CANVAS_PORT` with an exact HTTPS callback for the Bearings client. See [setup, external acceptance and screenshots](../user-guide/applications.md).


## Safari cannot open the callback on HTTPS port 8000

`https://localhost:8000/oauth/complete/oidc/` uses TLS against a plaintext HTTP listener. A running service there still cannot answer that request. The former lab callback returned to HTTP localhost:8000; browsers with localhost HSTS or HTTPS upgrade policies can upgrade it to HTTPS, because HSTS is scoped to the hostname across ports.

Update and start the existing lab:

```sh
git pull
python3 scripts/dev.py up --sso
```

Then start a **new** login at **https://localhost:9441/accounts/login/**. The old authorization response is tied to the previous redirect URI; do not edit or replay it. The callback now remains on **https://localhost:9441/oauth/complete/oidc/** (or the configured `BEARINGS_CANVAS_PORT`). No browser TLS/HSTS setting needs to be disabled.

Startup creates/verifies the separate Bearings client-provisioning job before app initialization. It narrowly migrates the exact generated legacy HTTP callback list to the exact HTTPS localhost/127.0.0.1 workspace callbacks, after checking retained client policy, PKCE and secret. Disabled state, users, roles, credentials and custom client fields are preserved. Modified callback lists, authentication policy or mismatched secrets fail closed for operator review rather than being reset. The generated private provisioning file lives in the Bearings secrets volume, outside Keycloak's realm-import directory. App/worker processes restart on explicit SSO startup so retained images load the updated callback too. Independently operated IdPs and NetBox callbacks are unchanged.


## Diagnose slow page navigation with an existing SSO session

The bundled lab has a standard-library diagnostic; it does not require browser developer tools or a new dependency:

```bash
python3 scripts/dev.py web-timing
# For the CIRCL identity:
python3 scripts/dev.py web-timing --username circl-analyst
```

After updating code, run `python3 scripts/dev.py up --no-build` first. The diagnostic refuses external/non-SSO environments and unexpected issuers/origins, verifies the lab CA, signs in through the real local Keycloak authorization-code flow with an existing synthetic account and the retained lab password, then measures the running HTTPS overview and Applications page. It also measures the direct HTTP and proxied HTTPS login pages before authentication. Two authenticated samples per page are separated by six seconds to include a request after the lab proxy's five-second DNS cache expires. Changed account passwords may require operator investigation if the retained lab credential no longer matches; the diagnostic never resets passwords or grants access. It signs out its own app session afterward.

Output contains phase, status and milliseconds only; no page bodies, authentication codes, cookies, passwords, tokens or inventory are printed. `ttfb_ms` is time to response headers, including redirects if present; `total_ms` includes reading the HTML body. These are HTTP measurements, excluding browser rendering. For existing SSO sessions, `server_ms.session` covers session loading, lazy authentication and current binding/lifetime checks, while `server_ms.django` covers that middleware plus the page response. On `/`, `server_ms.overview` covers the overview view/database aggregates/template rendering. The timing ranges overlap and must not be added. All values are milliseconds.

Compare `ttfb_ms` with `django`: a large gap directs investigation toward the connection/proxy path or processing outside the measured middleware. A large `session` points to authentication/session database processing. A large `overview` points to overview/database/template work. Missing `session`/`django` measurements on authenticated overview/Applications responses means the responding process may not be running the current instrumentation; a Git commit alone does not identify the live process. This evidence narrows the investigation and does not declare a slow deployment fixed. Source restrictions, current identity revocation checks and absolute session expiry remain intact; normal authenticated navigation does not query the IdP.


For slow overview processing, the diagnostic also reports `scope`, `companies`, `priority`, `render`, `database` and `dbmax`. The first four separate view phases; `database` sums database execute time, including planning/compilation, and `dbmax` is its slowest individual statement. These overlap the full `overview` and `django` ranges. PostgreSQL JIT is disabled only inside the overview's local transaction and restored afterward, preserving the caller's prior setting even inside an existing transaction. This avoids compilation overhead without changing global database configuration or current visibility. The application does not infer a particular deployment's root cause from local benchmark results alone.


If `priority` dominates a slow overview, inspect its submetrics `ranking` (candidate selection/counts/assets), `issuepreviews` (bounded issue IDs and scoped detail loading) and `legacypreviews` (remaining legacy CVE slots). The latter is skipped for cards already filled with four visible issue previews. These nested ranges overlap `priority` and database timing. Slow `database`/`dbmax` with fast `session` and Applications localizes a database path; it does not establish JIT as the cause. The follow-up user measurements remained slow after local JIT suppression, so that hypothesis did not explain that environment.

## Signing in as the local platform administrator

The bundled `platform-admin` is a Bearings local account, without a fixture Keycloak identity. Open **https://localhost:9441/accounts/login/** (or your configured Bearings HTTPS port), then use the **Local account / administrator sign-in** Username/Password form and the ordinary **Sign in** button. The SSO button takes you to a different identity store.

`python3 scripts/dev.py credentials` includes an explicit platform-admin entry and explains this local login route. Newly created local lab accounts use the generated password displayed at the end. If an account password has since been changed, that generated value is not a copy of its current password; bootstrap and this read-only command preserve existing passwords, disabled state, grants and SSO bindings. Production local accounts follow the operator's own credentials/recovery policy.

## Complete credential and URL directory

`python3 scripts/dev.py credentials` prints a service-by-service directory for the selected lab profiles. It lists the managed human login accounts for Bearings, NetBox, Keycloak (including `sso-admin`), FlowIntel and RT/RTIR; distinguishes local login, SSO, intentionally unassigned users and recovery; and reads the current Bearings usernames/active flags, including self-registrations. Self-registered/changed user passwords are not recoverable and are not presented as generated lab passwords. Machine API identities are not interactive demo logins.

The directory includes actual published Docker ports rather than guessing from defaults or the current shell. Links cover login, workspace, company/national entry, registration, pending registration/activation, Django admin, local outbox, NetBox inventory, Keycloak account/admin consoles, FlowIntel, RT and RTIR/recovery. Disabled profiles are omitted; unavailable mappings are marked instead of substituted. External NetBox mode shows only its configured safe HTTPS base URL and keeps external account management separate, without connecting to that server.

Generated initial passwords are labeled per service, including Keycloak's separate bootstrap administrator password. They are read from retained local files without rotating anything; changed/deleted/disabled accounts are not restored. Missing service/files are reported and do not hide the remaining directory. Treat the command's full console output as confidential: it contains passwords and must not be pasted into public issues/logs. It does not output API tokens, OIDC client secrets or database credentials.

## Registered company onboarding

Approved registered responsible persons can explicitly link an existing IdP identity through **SSO & access**, after local password confirmation and signed provider authentication. The bundled lab also has an operator-only, read-only-by-default `enroll-company-sso` command for IdP creation and dedicated native NetBox view/add/change permissions on the company's own inventory. Existing demo permissions stay unchanged. See [company SSO](../user-guide/company-sso.md) for commands, empty-inventory conversion restrictions, partial-stage recovery, external deployment boundaries and optional operator-attested MISP organization UUIDs. Managed native human usernames appear in `credentials`; initial enrollment passwords remain private operator receipts and are not current-password recovery.
