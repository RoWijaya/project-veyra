# First hosted staging deployment

## Scope and evidence

This plan is for RoWijaya/project-veyra, branch update, at ece621770f9a2d557c0c77c4ac65ca50601870e1. The local checkout and tracking reference matched at inspection. No hosting provider or target has been selected in the repository. This review used tracked files and local CLI help. The commands below are for an authorized operator after provisioning.

Stage 1 recorded 271 passing tests on PostgreSQL 17.12 and Redis 7.4.12, three browser engines, and a disposable Linux rehearsal for forwarded HTTPS, WebSockets, worker crash and stall, Redis interruption and encrypted restoration. That evidence belongs to the tested image and simulated integrations. Hosted ingress, provider acceptance, delivered alerts, inbox delivery and hosted recovery remain open. [Stage 1 test evidence](TESTING.md#stage-1-release-candidate) · [Release gates](STAGE-1-RELEASE-READINESS.md#external-release-gates)

## Recommended topology and access

For the first synthetic, low-traffic staging environment, use the shipped topology on one isolated Linux amd64 container host with Docker Engine and Docker Compose. Run a host TLS proxy on the public edge. Publish only the intended edge listeners. The proxy sends HTTP and upgraded WebSocket traffic to the web service's loopback port. The Compose stack runs one Uvicorn web process, one one-shot migration job, four independently supervised workers, PostgreSQL 17 and Redis 7. The application and workers attach to the internal dependency network and an outbound-capable network. The databases have zero published host ports. PostgreSQL has a named data volume. Redis has no persistent volume in this staging manifest.

This is a single-host failure domain with **moderate operational complexity**. The operator maintains six steady application and proxy processes, two backing services, one release migration, backup scheduling and alert routing. Size disk for PostgreSQL, media and retained archives. Set CPU and memory from observed startup, worker lag and browser traffic during staging. Use one replica per worker type initially. Keep separate namespaces, volumes, Redis, secrets, mail identities and test tenants for staging.

Managed PostgreSQL or Redis is a supported application connection pattern that needs an explicitly reviewed service topology. The shipped manifest pins its in-stack containers, depends on their health and overrides REDIS_URL with its internal service address. The migration job connects only to the internal network. A managed variant must change injection, dependency gates, and web, worker and migration routing together. Confirm session-capable PostgreSQL access, certificate-verified TLS where connections cross the host, and compatibility with Channels, Django cache, Redis PING and worker heartbeats. A hosted Redis-compatible service such as Valkey needs that same acceptance. This variant has higher initial coordination and verification cost. The repo supplies no cloud provisioning, hosted proxy, monitor, scheduler or managed-service override. [Compose manifest](../compose.staging.yaml) · [Dockerfile](../Dockerfile) · [Settings](../config/settings.py)

Required operator access and service ownership

- A staging host/project owner with an authorized deployment operator, restricted host access, a trusted source checkout, and Docker permissions. If distributing an image, use an approved registry and narrowly scoped build and pull access.
- DNS and TLS ownership for an exact staging hostname. Use an approved certificate issuer and renewal owner. Reserve a separate test domain or subdomain for the mail sender if policy calls for it.
- A separate secret store or approved restricted injection mechanism, a scoped PostgreSQL role and a backup/restore identity. For a managed variant, obtain authorized PostgreSQL and Redis endpoints, credentials and CA material.
- A protected log collector, alert destination, acknowledged on-call owner, encrypted backup storage and separate recovery key custody.
- An approved email sender, SMTP relay or Resend account, and allowlisted test recipients. Obtain optional Google OAuth, private Supabase Storage and independent tenant and platform Midtrans sandbox access only for features included in the acceptance scope.

## Requirements and verification

Every row still needs hosted evidence. The current column describes checked-in support and any applicable local proof.

| Requirement | Current and configuration status | Required infrastructure and hosted proof |
| --- | --- | --- |
| App and ASGI | Dockerfile builds Python 3.12, pinned dependencies and Django static output. Uvicorn serves config.asgi:application. Compose forces non-debug PostgreSQL mode. No approved hosted image is recorded. | Approved Linux image and runtime settings. Record commit and digest, run package and Django deployment checks, and serve liveness and readiness from the actual listener. |
| PostgreSQL | Authoritative for tenants, orders, queued work and served media. Compose runs PostgreSQL 17 on private storage. Local tests and a disposable restore passed. | Stage-only database and restricted roles. Use a session-capable endpoint for any managed topology. Verify private access, target database identity, an authenticated read, schema through 0043 and encrypted backup coverage. |
| Redis | Redis 7 serves Channels, shared cache, throttles and worker progress. Compose provides a private, plain internal Redis. It is transient. | A dedicated instance or an isolation design that prevents cross-environment access. Keep ports private. For networked access outside the host require auth and verified TLS. Check PING, Channels delivery, restart recovery and the expected client reconnect. |
| Workers | process_outbox, process_account_mail, process_billing and process_refunds run continuously. Compose restarts exited processes. Per-instance heartbeat expiry detects stale progress. Local replica, crash and stall tests passed. | Four supervised roles on the web image with the same runtime settings. Probe every replica. Demonstrate crash recovery, one stalled replica while its peer is healthy, and safe queue draining. Define a host response to an unhealthy process. |
| Scheduled work | Outbox refreshes pricing and banner boundaries. Account mail dispatches password-recovery deliveries. Billing advances subscriptions and retires expired signing material. Refunds polls pending Midtrans status. No separate app scheduler is shipped. | Keep workers running. Schedule backups and monitor probes externally. Confirm due work from a synthetic fixture and capture queue timestamps. Reserve --once, redrive and key retirement for reviewed operator actions. |
| WebSockets and WSS | Channels validates Host, secure scheme and exact Origin in non-debug mode, plus role, session or guest scope. Local forwarded transport and tenant isolation passed. | TLS edge with WebSocket upgrades, compatible connection timeouts and access to the ASGI listener. Verify staff and guest updates, reconnect, revocation and rejected foreign origin on the real hostname. |
| TLS and trusted proxy | Secure session/CSRF cookies, HTTPS redirect and HSTS are enabled in non-debug mode. Uvicorn honors forwarded headers from approved direct peers. No proxy is included. | Exact DNS name and valid auto-renewed TLS. Confirm the actual container-side peer for the proxy, which can differ from the proxy's host address. Keep the in-container loopback health probe trusted and restrict other peers. Record scheme, Host, Origin, CSRF and spoofed-header results. |
| Static assets | WhiteNoise serves compressed manifest assets produced by collectstatic at build time. The landing page also loads GSAP from jsDelivr. | Route /static/ to the app unless a separately reviewed asset setup replaces it. Verify a hashed CSS URL from page HTML, content type, cache behavior and landing motion or its fallback. No static runtime credentials. |
| Private media | PostgreSQL bytes serve through authorized application routes. Supabase is an optional private archive queued through outbox. Only local and simulated archive evidence exists. | For baseline, back up the database media and keep protected routes uncached at the edge. If archiving is in scope, require a private staging bucket and restricted server-side identity. Check normalized bytes, unauthorized access denial, archive delivery and recovery. |
| Email | Non-debug selects SMTP unless a Resend key is present. Password recovery uses account_mail. Team invitations send from the web process. Registration sends no email. Local and simulated cases passed. | Approved sender, relay or API, permitted egress from both processes, mail DNS records as required, and an allowlisted inbox. Verify password reset and team invitation, plus retry and recovered inbox delivery. |
| Payment callbacks | Tenant Midtrans QRIS and platform subscription checkout have independent readiness gates, credentials and callback routes. BCA new initiation is gated. Provider responses were simulated locally. | Leave optional checkout gated initially. For an approved sandbox, validate both distinct accounts separately through TLS, signed callbacks and authoritative reconciliation. Record which flow is enabled or deferred. |
| Monitoring and alerts | Structured logs, web probes, Redis group checks, per-worker progress and queue management commands are available. Delivered alerts remain unverified. | Protected log collector and monitor. Separate web, dependency, replica and backlog alarms. Record one acknowledged controlled alert and recovery for each class in the acceptance plan. |
| Backup and recovery | Encrypted PostgreSQL procedure and key verification exist. The disposable restore recovered media, orders, retained payment material and signing continuity. | Protected backup schedule, encryption recipient, immutable or write-restricted storage and separate key custody. Agree RPO, RTO and retention. Restore to isolation and record measured recovery, hashes, role boundaries and missing-key failure. |

## Environment variable checklist

Supply settings through approved secret management before running any hosted command. Keep the Compose interpolation file and the app runtime environment file protected. The Compose file receives its variables before app environment processing. The app file is shared by web, migration and workers. Check presence and intended scope without printing assignments or the rendered environment.

| Scope | Names | When required |
| --- | --- | --- |
| Compose inputs | VEYRA_STAGE_IMAGE, VEYRA_STAGE_ENV_FILE, VEYRA_STAGE_POSTGRES_PASSWORD, VEYRA_STAGE_PORT | Shipped Compose path. The last name is an optional host-loopback port override. |
| Runtime security | DJANGO_DEBUG, DJANGO_SQLITE_TEST, DJANGO_SECRET_KEY, DJANGO_SECRET_KEY_FALLBACKS, DJANGO_ALLOWED_HOSTS, DJANGO_CSRF_TRUSTED_ORIGINS, DJANGO_HSTS_SECONDS, VEYRA_TRUSTED_PROXY_IPS | Use non-debug PostgreSQL mode everywhere. Configure a distinct signing key, exact allowed hosts and trusted proxy peers. Include fallbacks only as needed. Configure approved HTTPS CSRF origins for the relevant cross-origin flows. |
| Process controls | DJANGO_SETTINGS_MODULE, PORT, VEYRA_WORKER_INSTANCE_ID | Defaults suffice for the stock image and Compose listener. Keep the in-container port aligned with the host mapping and health check. Override instance identity only when each process gets a unique value. |
| Private services | DATABASE_URL, REDIS_URL | Explicit staging database connection. The stock manifest injects REDIS_URL itself. Supply the managed Redis setting through an approved alternate topology. |
| Identity and recovery | ACCOUNT_SECURITY_ENCRYPTION_KEY, ACCOUNT_SECURITY_ENCRYPTION_FALLBACK_KEYS, MFA_REQUIRE_PRIVILEGED | Stable key for privileged MFA and TOTP. Keep privileged MFA enabled. Keep prior keys as required for recovery. |
| Authorized mail | DEFAULT_FROM_EMAIL, RESEND_API_KEY, EMAIL_HOST, EMAIL_PORT, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD, EMAIL_USE_TLS, EMAIL_USE_SSL | Configure one approved transport. An API key selects Resend. For SMTP choose the relay's TLS mode and keep STARTTLS and implicit TLS mutually exclusive. |
| Tenant payment configuration | PAYMENT_CREDENTIALS_ENCRYPTION_KEY, PAYMENT_CREDENTIALS_ENCRYPTION_FALLBACK_KEYS, MIDTRANS_LEGACY_SIGNING_CONNECTIONS | Required payment key when using tenant merchant storage. Set credentials per business in the owner UI. Leave the legacy list empty unless a specific migration is approved. |
| Platform sandbox checkout | VEYRA_BILLING_MIDTRANS_ENV, VEYRA_BILLING_MIDTRANS_SERVER_KEY, VEYRA_BILLING_MIDTRANS_SIGNATURE_SECRET_KEY, VEYRA_BILLING_PUBLIC_ORIGIN, VEYRA_BILLING_MIDTRANS_APPROVAL_REFERENCE, VEYRA_BILLING_MIDTRANS_APPROVED_AT | Conditional on a separate sandbox account and approval. Leave gateway credentials and approval unset during baseline staging. |
| Platform rotation and compatibility | VEYRA_BILLING_MIDTRANS_ALLOW_LEGACY_SIGNATURE, VEYRA_BILLING_MIDTRANS_PREVIOUS_SIGNATURE_SECRET_KEY, VEYRA_BILLING_MIDTRANS_ROTATED_AT, VEYRA_BILLING_MIDTRANS_PREVIOUS_SIGNATURE_UNTIL | Conditional on an explicitly accepted drain or rotation. First staging needs none of these. |
| Private archive | SUPABASE_MEDIA_URL, SUPABASE_MEDIA_BUCKET, SUPABASE_SERVICE_ROLE_KEY | Optional. Supply the complete group or leave it unset. |
| Optional Google OIDC | GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REDIRECT_URI | Enable only with an approved staging client and the exact HTTPS callback at /auth/google/callback/. |
| Backup operator | VEYRA_BACKUP_RECIPIENT, PGSERVICEFILE | Use approved OpenPGP recipient and private PostgreSQL service definitions for the backup host. These are operator inputs. |

[Configuration formats](ENVIRONMENT.md)

## Risks and unresolved decisions

| Priority | Blocker or decision | Required before |
| --- | --- | --- |
| Critical | Select and authorize the staging target, DNS owner and operator. Approve the exact image, protected environment injection, independent signing and MFA key custody, and staging database ownership. Require closed dependency ports and a trusted proxy plan. | Starting the hosted stack. Keep public ingress restricted until the private target, certificate and proxy trust are demonstrated. |
| Critical | For any nonempty database, establish a verified encrypted recovery point and confirm the target identity before migration. Initial staging should start from a new isolated database with synthetic data. | Applying migrations to data that must be retained. |
| High | Prove hosted TLS/WSS and role boundaries, web and dependency probes, worker restart and stalls, backlog alerts and operator acknowledgement. Approve backup retention, RPO/RTO and test a hosted restore. | Baseline staging acceptance. |
| High | Approve sender and test mailbox for email acceptance. Approve each separate sandbox account, allowed operations and evidence before enabling payment. BCA capability remains deferred. | Acceptance of the corresponding feature. |
| Medium | Choose whether to enable private archiving, Google OIDC, hosted printing or a managed dependency variant. Size disk and workers after a representative staging exercise. | Acceptance for an enabled feature or before moving from the reference topology. |
| Low | HSTS preload requires a separate domain-wide decision. The recorded W021 is an advisory. Additional replica capacity and deployment automation may follow the first acceptance. | Optional enhancement. |

## Operator runbook

Execute only after the target, access controls, maintenance window and credentials are approved. Use synthetic data. Keep debug disabled and leave external payment, OIDC and archival features gated until their respective steps. Commands use Bash on the proposed Linux Compose host. For an alternate topology map the same roles and checks to the approved platform and review the resulting configuration first.

### 1. Provision the host and identify the artifact

- [ ] Provision the isolated host, Docker, restricted operator access, persistent encrypted storage, staging DNS and edge ownership. Record where backups and logs will go.
- [ ] Check out the approved revision in a staging release directory. Obtain the reviewed image by digest or build from that exact revision. Inspect only the chosen image identifier. Complete OS and Python dependency review on the proposed artifact.

~~~bash
git rev-parse HEAD
docker compose version
docker image inspect --format '{{.Id}}' "$VEYRA_STAGE_IMAGE"
~~~

For a local image build on the release host, use the authorized build tag, then record its ID and reference it from the protected Compose inputs.

~~~bash
docker build --platform linux/amd64 --tag "$STAGE_BUILD_TAG" .
docker image inspect --format '{{.Id}}' "$STAGE_BUILD_TAG"
~~~

The shell values used in example commands are operator inputs. Copy the reviewed image reference and required Compose settings into the protected interpolation file by the approved access method. Supply an absolute app-env file path. Use this function for every subsequent Compose command to keep project and file selection explicit.

~~~bash
stage() {
  docker compose --project-name veyra-stage \
    --env-file "$STAGE_COMPOSE_ENV" --file "$STAGE_RELEASE_DIR/compose.staging.yaml" "$@"
}
stage config --quiet
stage config --services
~~~

### 2. Provision private PostgreSQL

- [ ] For the reference stack, provision the PostgreSQL volume and the dedicated staging database identity. The shipped service creates the database veyra_staging under its staging login, and the runtime connects via postgres. For a managed layout review migration and runtime roles, private DNS and routing, and certificate verification. Ensure migration DDL and data restore privileges are scoped to staging.
- [ ] Verify database host, identity and expected empty schema from the authorized shell. Record backup policy before using durable staging data.

### 3. Provision private Redis

- [ ] Use the dedicated internal redis service for the stock stack. In the managed variant verify authentication, verified TLS, namespace isolation and the compatible command set. Review firewall and running port mappings. Start the private dependencies and check them from inside the stage.

~~~bash
stage up -d --no-build --wait postgres redis
stage ps
stage exec -T postgres pg_isready -U veyra -d veyra_staging
stage exec -T redis redis-cli PING
~~~

For an authenticated PostgreSQL read from the approved private network, use the protected service definition and run:

~~~bash
psql --dbname="service=$STAGE_MONITOR_PGSERVICE" -X -v ON_ERROR_STOP=1 -Atc 'SELECT 1'
~~~

### 4. Plan migrations and deploy the app

- [ ] Complete the runtime and feature environment review before startup. Confirm every configured endpoint and outbound identity is staging-only. Fence unapproved mail and provider egress and hold their workflow tests until approval. Keep the public edge closed to participants pending the network and TLS checks. Run this read-only preflight using the candidate image and private dependencies.

~~~bash
stage run --rm --no-deps migrate python -m pip check
stage run --rm --no-deps migrate python manage.py check --deploy
stage run --rm --no-deps migrate python manage.py migrate --plan
~~~

- [ ] Review the plan against the expected schema and target. The stack applies migrations once with its migrate service, then starts web and workers after dependency health and migration success.

~~~bash
stage up -d --no-build --wait
stage ps -a
stage exec -T web python manage.py migrate --check
stage exec -T web python manage.py check_staging_web
stage exec -T web python manage.py check_realtime
~~~

Expected state is a successful migration container and healthy web and workers. Investigate a nonzero migration result before retrying. Preserve schema and data during an application rollback. Use the recorded migration rollback notes, stop incompatible workers, and restore only to an approved isolated target if recovery is needed. [Migration and rollback](STAGE-1-RELEASE-READINESS.md#migration-and-rollback)

### 5. Supervise the workers

- [ ] Verify each worker's own progress from its container. For multiple replicas repeat the index for every instance. Confirm a graceful shutdown window and how operators handle a hung process after the heartbeat expires. A Docker health failure alone does not restart the process.

~~~bash
stage exec -T --index 1 outbox python manage.py check_worker outbox
stage exec -T --index 1 account_mail python manage.py check_worker account_mail
stage exec -T --index 1 billing python manage.py check_worker billing
stage exec -T --index 1 refunds python manage.py check_worker refunds
stage exec -T web python manage.py check_operational_queues
~~~

### 6. Confirm environment and onboard operators

- [ ] Confirm secret versions, scoped database and mail identities, feature flags and key custody. Verify the same environment class is used by web, migrate and workers. Reserve account recovery access for named staging operators. Bootstrap any administrator through approved access, then enroll MFA. Use two synthetic tenants and separate staff and guest sessions. Keep test identity and credential values outside evidence logs.

### 7. Configure domain, TLS and WSS

- [ ] Configure the edge for the exact staging hostname and certificate renewal. Forward to the loopback published HTTP port, preserve the approved Host, overwrite client-supplied forwarded scheme and address headers, and allow WebSocket upgrades. Only permit the approved direct proxy peer to supply forwarding. Include the in-container loopback health probe. Validate the actual peer as seen by Uvicorn. Do not expose the upstream externally.
- [ ] For non-idempotent requests and browser sockets, verify same-origin success and foreign-origin denial. With two authorized browser contexts, confirm a real guest or staff action reaches its scoped peer without a reload. Check the staff orders and signed guest menu streams, plus reconnect and revocation. Record status and route pattern with guest tokens omitted. Verify TLS with normal certificate validation.

~~~bash
curl -fsS -o /dev/null -w 'health status=%{http_code}\n' "https://$STAGE_HOST/healthz/"
curl -fsS -o /dev/null -w 'readiness status=%{http_code}\n' "https://$STAGE_HOST/readyz/"
curl -sS -o /dev/null -w 'HTTP status=%{http_code}\n' "http://$STAGE_HOST/healthz/"
curl -sS -o /dev/null -w 'wrong Host status=%{http_code}\n' -H 'Host: outside.invalid' "https://$STAGE_HOST/healthz/"
~~~

Expect HTTPS success and an intentional HTTPS redirect or explicit edge denial for cleartext HTTP. Check the redirect destination, secure cookie flags and HSTS from the approved browser or redacted headers. Test hostile Host and Origin only against the authorized stage. Verify the edge and application fail closed and direct dependency and upstream ports remain unreachable from the authorized external test vantage point.

### 8. Verify static files and private media

- [ ] Load the public landing, Management and the guest menu. Confirm a hashed CSS response and visible styles after reload. Preserve site-managed cache and security headers. Portal, private preview and protected media should stay outside shared cache. Test the menu, media, product visibility and publication across two tenants using distinct sessions.
- [ ] If Supabase archive is selected, confirm server-side egress, credentials and private bucket policy. Upload one synthetic asset and confirm the outbox archived it privately. Record object digest and unauthorized denial. PostgreSQL content should remain usable while the archive is unavailable.

### 9. Verify password recovery and invitations

- [ ] Confirm approved sender and scoped recipient routing before enabling mail delivery. Verify SMTP TLS or Resend HTTPS and mail DNS requirements. Walk password reset and team invitation with authorized test inboxes. Registration and login do not send verification mail. Record provider acceptance and inbox receipt without including reset links or mail bodies. Demonstrate retry and recovery under a safe controlled failure.

### 10. Install monitors and test alerts

- [ ] Monitor web liveness, dependency readiness, authenticated PostgreSQL, Redis, every worker replica and queue delay or exhaustion separately. Schedule the probes outside the request process. Run controlled staging incidents for worker exit, stale progress and dependency loss after authorization. Record alert delivery, acknowledgement, recovery and cleanup. Preserve redacted request IDs and timestamps. [Worker incident handling](OPERATIONS.md#replica-progress-and-queue-incident-response)

### 11. Keep payment sandbox approval separate

- [ ] Baseline staging uses counter tender and may still exercise signed QR ordering. Keep tenant QRIS and platform checkout gated until acceptance is authorized. Tenant Midtrans uses POST /api/payments/webhooks/midtrans/. Platform Midtrans uses POST /api/billing/notifications/midtrans/. Route only the applicable callbacks and preserve the request body and headers. Keep the two merchant identities, secrets and accounting records separate.
- [ ] Tenant onboarding requires an existing sandbox QRIS status reference, matching merchant evidence and a separate operator approval based on reviewed Write and callback evidence. The application gate prevents the first new in-app charge before approval. Agree how the provider supplies sandbox evidence and who can authorize the first restricted end-to-end run. Defer the feature if a sanctioned process is unavailable. Platform checkout independently requires its HTTPS origin, dedicated signing material and dated approval. Complete scoped acceptance for signed delivery, read-back and duplicate or delayed callbacks. BCA remains gated. [Payment acceptance](PAYMENTS.md#provider-acceptance) · [Stage 1 payment gates](STAGE-1-RELEASE-READINESS.md#external-release-gates)

### 12. Rehearse backup and restore

- [ ] Approve a schedule, retention and measured recovery objectives. Select a separate recovery scope with no provider, mail or callback egress. Configure an encrypted scheduled archive and protected manifest with checksums, media versions and key version references. Configure PITR if the approved recovery point objective needs it. Keep current and retained Django, MFA and payment keys separately recoverable.
- [ ] Use the existing encrypted backup and restore procedure. Restore to an empty staging recovery database. Run check_recovery_keys with the protected signing marker, check the migration plan, then validate tenant scope, media hashes and the order ledger. Measure backup cutoff and restore time. Demonstrate expected failure without a required historical key. [Encrypted backup and recovery commands](DEPLOYMENT.md#encrypted-backup-and-retention)

### 13. Record staging acceptance

- [ ] Record image, topology, migration, network and browser evidence, each worker probe, acknowledged alerts, restore results, and the disposition of each optional feature. Keep receipts, emails, payment bodies, credentials and signed guest URLs out of reports. Use a redacted status, timestamp and operator or incident reference. [Existing release gates](STAGE-1-RELEASE-READINESS.md#external-release-gates)
- [ ] Sign off only on the tested scope. Keep an unresolved feature gated and the environment for approved participants. A successful health check alone does not establish operational or provider acceptance.

## Automation and approvals

| Can be automated after provisioning | Requires a decision or witnessed approval |
| --- | --- |
| Build and digest capture, quiet Compose validation, migration planning, controlled application rollout, package checks, private dependency probes, ASGI checks, static and browser regression, queue and worker health probes, scheduled encrypted backups and alert routing. | Target and DNS ownership, image advisory review, secret provisioning and custody, database migration authorization, trusted proxy allowlist, recipient and sandbox permissions, acknowledging a delivered alert, verifying inbox and callback receipts, RPO/RTO and retention, and final hosted sign-off. |

The first decision is to approve the single-host reference stack or select a managed layout and name the operator who owns it. Run the network, backup and alert checks before widening staging access. Keep optional external capabilities gated until their owners provide evidence.
