# Veyra staging acceptance — 2026-12-09

**Staging acceptance is FAIL. Hold deployment and Production promotion.** The candidate fixes the account-throttle failure paths locally. Hosted Preview acceptance and separation from Production remain open. Branch `update` is based on `1c403da`. The failed and most recent hosted Preview runs `ece6217`.

## Priority and ownership

| Priority | Finding | Exit criterion |
| --- | --- | --- |
| P0 | Preview returned HTTP 500 on verification resend. Its safe log recorded `ValueError` without the originating operation. The running build lacks this candidate's fix. | Review and approve a Preview deployment of the candidate. Confirm its exact revision. Recheck resend using an approved identity and correlate the request ID and safe operation field. |
| P0 | Vercel scopes both `REDIS_URL` and `DJANGO_SECRET_KEY` to Preview and Production. The Preview database and CA are scoped to Preview, but their sensitive runtime values could not be reconciled with the local Sydney connection. | Provision and verify an isolated Preview Redis endpoint and signing key. Verify the effective Preview database project and certificate settings. Update only isolated staging configuration after approval. |
| P1 | The staging Redis instance has one live local account-mail heartbeat and none for outbox, billing, or refunds. Hosted worker supervision and alerts are unverified. | Run the four expected worker roles on a supervised staging host. Verify per-instance heartbeats, queue ages, restart behavior and an acknowledged alert. |
| P1 | Hosted WSS, device workflows, mail inbox receipt, payment providers and recovery remain unverified. | Run the staged acceptance sequence below. Keep payment channels gated until their respective sandbox evidence is accepted. |
| P2 | Django's deployment check advises HSTS preload. Catalogue and voucher list tests also emitted unordered-pagination warnings during the initial suite. | Review domain preload policy separately. Add deterministic ordering and a pagination regression before relying on large catalogues. |

## Acceptance matrix

PASS refers to the environment shown. Hosted workflow acceptance is separate from tests on disposable loopback services.

| Workflow | Local or direct staging evidence | Hosted Preview status |
| --- | --- | --- |
| Signup, verification and resend | PASS locally. Registration, inactive accounts, resend cooldown, replacement/single-use links, counter loss, cache failure and CSRF are tested. Chrome exercised signup and resend with synthetic recipients and console mail. | FAIL. Hosted resend returned HTTP 500. Candidate behavior and inbox delivery are NOT VERIFIED. |
| Login, logout, password recovery and MFA | PASS locally. Coverage includes unverified-login rejection, session rotation, POST-only logout, MFA and revoked sessions, expiring reset tokens, neutral reset responses and the cache failure paths. Chrome exercised sign-in and reset request. | NOT VERIFIED. Requires an approved hosted account and inbox. |
| Session and ingress security | PASS locally for CSRF, secure and HttpOnly session cookies, secure CSRF cookies, SameSite Lax, HTTPS redirect and proxy tests. `check --deploy` returned only the HSTS preload advisory. | NOT VERIFIED. Verify effective settings and headers at the approved ingress. |
| Tenant isolation and permissions | PASS locally. Tests cover cross-tenant HTTP and WebSocket denial, location permissions, inventory/purchasing scope and access revocation. | NOT VERIFIED. Repeat with two separate staging tenants. |
| Ordering, catalogue and POS | PASS locally. Chrome covered editor publication and restore, signed table and takeaway menus, filtering, order creation, simulated cash tender and receipts. Backend tests cover signed order scope and server-side pricing. | NOT VERIFIED. Repeat as guest and staff on the hosted revision. |
| Kitchen and bar, inventory and purchasing | PASS locally through station scope and revocation, preparation gating, stock movements, purchasing and rollback tests. | NOT VERIFIED on physical devices or hosted live handoff. |
| Payments, billing and refunds | PASS locally for provider mocks, signing and replay handling, merchant readiness gates, refund limits and reconciliation paths. Browser merchant setup used synthetic keys and kept the unapproved provider gated. | NOT VERIFIED for provider sandboxes, callbacks, settlement or refunds. No real financial action was taken. |
| Real-time and outbox | PASS locally. Real Redis group delivery, Chrome POS live updates, and authorization and revocation regressions ran. | NOT VERIFIED on the actual Vercel Python/ASGI route. Prove WSS, reconnect and permission revocation on the exact deployment. |
| Database, Redis and mail transport | PASS for direct local-to-staging access. Sydney PostgreSQL has 61 migration records and verified TLS. Local Upstash returned PONG. Gmail accepted one previously approved verification delivery. | NOT VERIFIED for effective Preview endpoints or inbox receipt. The worker was left as found. |
| Backup, restoration and monitoring | Existing disposable restore evidence is documented. The current audit did not run a new hosted backup or alert drill. | NOT VERIFIED. Require encrypted backup, isolated restore, approved RPO/RTO and an acknowledged alert. |

## Candidate changes

- [Shared account rate limiter](../core/account_rate_limit.py) increments Redis counters and establishes missing expiry in one atomic script. Existing expiry is preserved. Other cache backends retain a bounded retry. [Resend and login](../core/views.py), [password recovery](../core/password_recovery.py), and [MFA](../core/identity.py) use it. Resend and login return 503 when the throttle is unavailable. Once credentials are accepted, login continues even if deleting the counter fails.
- [Safe formatting](../core/observability.py) exposes only the fixed cache operation, exception type and request ID under the existing Preview diagnostic flag. A malformed Redis URL is distinct from counter initialization, retry or cooldown failure. The historical 500 cannot be attributed to a specific operation from its existing logs.
- [Account regressions](../core/test_account_recovery.py) cover counter loss, the resend cap, safe logging, failed login throttling and neutral recovery on cache outage. [Landing regression](../core/tests.py) now checks the current hero markup while retaining its response and security-header assertions. No schema changes.

## Verification record

- After the atomic Redis expiry and non-fatal login cleanup fixes, `manage.py test --noinput --parallel 3` passed all **283** tests on disposable PostgreSQL 17 and Redis 7. The added tests cover missing and persistent counter expiry, preservation of an active window, and successful login when cache cleanup fails.
- `manage.py test --noinput --parallel 3` passed all **281** tests against disposable PostgreSQL 17.12 and Redis 7.4.12 with the standard password hasher. A separate serial run of the final tree passed all **281** using a fast hasher only inside the test process. The earlier run found one stale landing-page assertion, corrected above.
- `manage.py check`, `makemigrations --check --dry-run`, and `check_realtime` passed locally. A separate real Django RedisCache probe passed initialization, increment, and recovery from a missing counter. The non-debug deployment check reported `security.W021` for optional HSTS preload.
- [Priority workflows](../tests/browser/priority-workflows.cjs) and [ordering builder](../tests/browser/ordering-builder.cjs) both passed in installed Chrome against the loopback ASGI fixture. The priority run used a disposable encryption key for mock merchant configuration, and local console mail used synthetic recipients. Firefox and WebKit were unavailable for this run. No external payment, refund or email delivery was initiated.

## Required sequence before Production

1. Review the uncommitted candidate. Obtain approval before pushing or deploying to Preview. Provision isolated staging Redis and signing material through staging-only settings. Confirm Sydney PostgreSQL with `verify-full` and the expected Vercel CA setting. Align the staging worker signing key with Preview. If the key changes, use newly approved test links rather than carrying a Production signing key into staging.
2. Deploy the approved candidate to protected Preview only. Confirm the exact build revision, health/readiness, migration level, secure cookies, proxy rules and diagnostic flag. Keep Production unchanged.
3. Supervise `process_account_mail`, `process_outbox`, `process_billing` and `process_refunds` in the isolated staging topology. Verify `check_worker` for each replica and `check_operational_queues`. Prove stalled and restarted worker alerting with synthetic work.
4. Approve a staging recipient before mail tests. Verify registration, inbox receipt, activation, resend and cooldown, login/logout, password reset, expired or reused links and MFA. Record statuses without email addresses, tokens or cache keys.
5. Run two-tenant denial checks and the signed guest, POS, kitchen/bar, inventory and purchasing flows on the hosted revision. Verify WSS, reconnect and revocation, including on representative station hardware where required.
6. Obtain approved sandbox provider evidence for each enabled tenant or platform channel, including signed callback replay and reconciliation. Keep unaccepted channels gated. Rehearse an encrypted backup restore in isolation, confirm alert acknowledgement and agree rollback, retention, RPO and RTO.
7. Review the completed matrix and get explicit release approval before any Production change. Keep unverified workflows gated or outside the approved launch scope.

[Hosted topology and worker requirements](HOSTED-STAGING-RUNBOOK.md) · [Incident and queue operations](OPERATIONS.md) · [Deployment and rollback](DEPLOYMENT.md) · [Provider gates](PAYMENTS.md) · [Vercel Python ASGI and WebSockets](https://vercel.com/i/wsgi-vs-asgi)
