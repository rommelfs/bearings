# MISP: customer permissions and separate CIRCL investigation

Status: implemented bounded read/cache pilot with **optional customer-owned MISP connections**. The proposed server is `https://misppriv.circl.lu`; it has not been authenticated/validated live here. No real key was provided or used. A universal CIRCL analyst key cannot stand in for a customer's MISP permissions.

## Customer setup

1. A platform administrator approves the MISP destination under **Bearings administration → MISP servers** (`/admin/portal/mispserver/`). Migration 0043 creates a disabled CIRCL MISP entry; approving it makes the URL selectable, without contacting MISP or creating any credential. Saved endpoint URLs cannot be repointed; create a new catalog entry instead. Private destinations/proxy-DNS allowlists remain explicit operator settings.
2. The customer signs in with their **individual Bearings account**, opens **My MISP → My personal MISP connection**, selects their own company and the approved server, and enters **their own personal read-only MISP key**. The URL is shown; arbitrary customer-supplied destinations are not accepted.
3. Setup reads only `GET /users/view/me` using that key, pins the returned native MISP user ID, and encrypts the key. It neither imports CIRCL data nor grants company roles. A complete background snapshot using this same key is required before events appear. Native-ID entry and CLI access are unnecessary for customers.
4. **My MISP** shows only that user's available personal caches. Key replacement must retain the native MISP identity while connected. Disconnect removes the stored encrypted key and hides the cache. Connecting another native account afterward creates a new connection; old cached data is never reassigned.

MISP is optional. Companies without a MISP account/key can continue to use inventory, public vulnerability matching and separately reviewed notifications. A company administrator or colleague does not inherit another member's key/cache. Current membership in the connection's company is required, even for a user who belongs to several companies. Local infrastructure research stays within that connection's company; choosing a company does not assert that every MISP event describes that company or prove infrastructure ownership.

The native MISP API response under the customer's key determines event and attribute visibility. Bearings does not substitute a CIRCL/operator key on failure, missing credentials, decryption errors or empty results. Customer connections cannot use operator environment-key mode. The same UUID can have a narrower attribute set in a customer cache than in a CIRCL cache; they remain different records. Raw content, titles, counts and derived research never cross those caches. Native `Org`/`Orgc`, company UUID references and email matches do not grant access.

## Credentials and lifecycle

Customer keys are write-only UI inputs, encrypted using Fernet with a purpose/owner/company/connection-bound key derived from the private Django application secret. They are never shown again or returned in HTML, query strings or audit data. The public development fallback/short application secret cannot store a key; the bundled stack's generated private secret supports this automatically. Keep `DJANGO_SECRET_KEY` outside Git. App-secret rotation requires retaining the old value in Django `SECRET_KEY_FALLBACKS` until credentials have been re-encrypted/reconnected; losing all applicable encryption secrets requires reconnection, never a CIRCL fallback. This protects stored API keys, not entire databases/backups.

Setup has a per-user ten-attempt/ten-minute limit and CSRF protection. Native user responses can include auth keys: only the ID is consumed, and secret-bearing local variables/POST values are excluded from production exception reports. Source ownership/native ID/endpoint/credential nonce cannot be repointed after a personal key has been stored. A disabled endpoint, changed policy, lost membership, inactive owner or disconnected key suspends access. A former company member can still remove their own stored key, without access to company details or cached events. Disconnect does not revoke the native MISP key or erase old backups; users manage native key revocation separately. Cached payload retention and database/backup protection remain operator responsibilities.

## Read/cache contract and permission freshness

The pinned [MISP 2.5 OpenAPI](https://github.com/MISP/MISP/blob/7dce1ef58bc16f0249ea4b53b2a29585645145a3/app/webroot/doc/openapi.yaml) documents `Authorization: <API-key>` and read-only `POST /events/restSearch`. The [self-user endpoint](https://github.com/MISP/MISP/blob/7dce1ef58bc16f0249ea4b53b2a29585645145a3/app/Controller/UsersController.php) resolves `/users/view/me` to the authenticated account. Restricted key endpoint allowlists must permit both self-read and event search. No write/publish/sync-user permission is required.

Background snapshots recheck the pinned native identity with the same key
before each worker turn. Event search requests verified HTTPS with no
redirects, order events by native ID and exclude attachments and deleted events.
A response that exceeds 2 MB or stalls past its read timeout is retried at the
same offset with fewer results per page (ten, five, then one). The smaller
page size can be saved before any events have been read. A window that exceeds the cache limits can be retried with a shorter duration. A remaining one-event size violation gets a specific connection status. The 2 MB response cap, 500-event/20 MB
snapshot limits and per-request timeouts remain in force.

Each worker turn has a 30-second response budget plus a possible bounded in-flight socket wait. On reaching that budget
after progress, it saves a private checkpoint under the same source. The
next turn checks the exact credential and ownership context and checks the
last page against MISP before advancing. A resumed scan verifies the
ordered visible event identities and revision timestamps again with metadata
queries before publication. A changed boundary or event manifest restarts
the scan. This remains a paginated read of a changing upstream service, not
an upstream transactional snapshot. Staged data is inaccessible through
the UI and is discarded on failure, credential changes or connection
retirement. Expired checkpoints are never published.

Only a complete bounded snapshot is applied under the source lock. Earlier
complete data is retained but unavailable during an incomplete or failed
refresh. Cache freshness is measured from the start of collection, not the
time the last page arrived. The connection status distinguishes in-progress
refreshes and oversized responses from general upstream errors. No inventory,
company name or contact is uploaded to MISP.

Personal sources default to a 30-day event-modification window configurable
from 1 to 365 days. A worker cycle pins the native `event_timestamp` bounds
for all pages and manifest checks and refuses rows outside them. If the window
exceeds the response or snapshot size limits, or reading one event times out,
the next turn tries a shorter
window from seven days, one day, six hours and one hour, using only durations
below the current choice. The next scheduled refresh reuses a successful
shorter duration until the owner saves the requested window again. Operators
can select a window for staff sources; an unset staff window keeps the
existing unfiltered protocol. The cache and UI record the actual window;
changing the setting invalidates a pending scan without replacing the key.


Defaults are a five-minute refresh and ten-minute maximum cache age (operator configurable up to sixty). Native permission revocation therefore has a bounded delay until refresh/expiry, not instantaneous per-request upstream enforcement. Navigation never calls MISP or renews stale permission evidence. This is a read cache, not native MISP replication or a strong upstream snapshot. Incremental synchronization for larger corpora remains future work.

Local CSRF-protected research checks at most 100 attributes, 2,000 visible verified claims and 100 output leads, with explicit incompleteness. It supports public individual IPs, domains/hostnames and domain|IP values using address arithmetic/DNS label boundaries. For a customer connection it can only match that company. Private/unverified assignments, historical attribution and software/version matching are not implemented. Matches are leads, not compromise/affectedness proof; no finding, risk score, notification or upstream sighting is created.

## CIRCL investigation stays separate

A CIRCL analyst may retain an internal connection using their own broad MISP rights, managed with `python3 scripts/dev.py configure-misp --owner ANALYST --misp-user-id NATIVE_ID`. This environment-secret installer is for staff investigation, not customer onboarding, and refuses customer owners. A CIRCL cache is never a customer cache or fallback. A platform account has no blanket event-reading bypass. Old manual reader grants do not authorize access; migration 0039 quarantined previous shared-key caches rather than transferring them.

Even when CIRCL can read every event, forwarding content or derived notices to a company remains a separate recipient/handling decision. No TLP:RED content enters company dashboards, maps or notifications just because CIRCL can see it. Customer reads here are their own authorized upstream access, not redistribution of CIRCL's data.

See [customer guide](../user-guide/personal-misp.md) and [validation](../validation.md). Actual private-service version/key/native distribution acceptance, production retention/recovery and large-corpus synchronization remain open. No live MISP write, production notification, native user creation or public deployment was performed.
