# Veyra Preview Security Assessment

**Assessment date:** 2026-12-10

**Target:** Vercel Preview, branch `update`

**Repository commit:** `8a53bea5740d257d18eba206e81d52265473cd16`
**Assessment type:** Static review, isolated local tests, dependency checks, and one bounded unauthenticated Preview request. This is not a complete dynamic penetration test: Vercel Deployment Protection blocked application access.

## Executive summary

No confirmed exploitable vulnerability was found in the reviewed source. Authentication, tenant checks, payment transitions, provider callbacks, device authorization, QStash signature verification, and WebSocket access have substantial server-side checks.

The largest unresolved risk is Preview configuration. Vercel confirms that `DJANGO_DEBUG` is scoped to Preview and Production, but hides its value. The Preview root redirects unauthenticated requests to Vercel SSO. I did not follow that redirect or bypass protection, so I could not verify runtime DEBUG, headers emitted by Django, TLS settings, Redis TLS, or database contents. Owner, Full Staff, Restricted Staff, and Disabled test accounts remain **NOT TESTED**.

The complete local suite ran against in-memory SQLite with external services disabled. It reported 278 passed, 2 failed, 7 errors, and 3 skipped. The failures point to SQLite or absent Redis limitations, but PostgreSQL-and-Redis verification is still required before treating them as environmental artifacts.

## Scope and evidence

- Vercel CLI identified deployment `project-veyra-pwhj9gafk-veyra-staging.vercel.app` as Preview, branch `update`, commit `8a53bea5740d257d18eba206e81d52265473cd16`, state Ready.
- One unauthenticated `GET /` returned HTTP 302 to `vercel.com/sso-api`. The redirect was not followed. No protection token or bypass was used.
- Vercel environment inspection reported names and scopes only. Sensitive values were not retrieved. `vercel env run` could not inject sensitive values into the local Python process. An absent value in that process is not evidence that the Vercel runtime lacks it.
- No database connection or account query was made. No external Redis, SMTP, payment, or QStash provider operation was made; isolated tests used a non-listening loopback Redis port.
- No Production values or customer accounts were accessed. Some Vercel metadata lists variable targets that include Production; this records scope metadata only, not Production values.
- The repository was clean at assessment start. `.env.preview.local` is Git-ignored. No application, database, deployment, or environment changes were made.

## Tools and workflows

### Executed

- Read suite `AGENTS.md`, `rules/hunting.md`, `rules/never-submit.md`, SAST methodology, and relevant workflow instructions.
- Read pentest-agents scope-check result: `NO_SCOPE_FILE`. The user supplied explicit authorization for the Preview branch, so only a bounded request to the Vercel-confirmed Preview host was attempted.
- Used the suite's prior file ranking and independent static reviews for authentication/input handling, tenant isolation, and payment/realtime paths. An adversarial review rejected a suspected station-payment issue.
- Inspected Vercel deployment and Preview variable-scope metadata without reading secret values.
- Ran `python manage.py test --noinput` with process-only isolation: `DJANGO_SQLITE_TEST=1`, `DJANGO_DEBUG=1`, a non-listening local Redis URL, and QStash disabled. Test output was captured and not printed.
- Ran `python manage.py check`, `python manage.py makemigrations --check --dry-run`, and `python manage.py check --deploy` under isolated SQLite settings.
- Ran `pip-audit -r requirements-release.txt --disable-pip --no-deps --desc off --progress-spinner off` and `pip check`.
- Ran Ruff without applying fixes.
- Searched source for raw SQL, HTML sinks, unsafe deserialization, outbound URL requests, and common committed-secret patterns. Only file paths and safe diagnostics were emitted.

### Unavailable or not run

- The installed `pentest-agents` executable supports `install`, `uninstall`, `verify`, `list`, and `render`; `/sast`, `/surface`, `/hunt`, `/validate`, `/triage`, `/report`, and `/quality` are skill prompts, not CLI subcommands. The full multi-pass SAST pipeline was not run as an executable workflow.
- Semgrep, CodeQL, Bandit, Safety, and Nuclei were unavailable. `pip-audit` was available.
- Active authenticated API, browser, and WebSocket testing was blocked by the Vercel SSO redirect and lack of isolated test credentials. No protection bypass was attempted.
- PostgreSQL/Redis-backed concurrency tests were not run. Starting local containers would change local infrastructure; no such change was authorized in this assessment.

## Coverage matrix

| Area | Status | Evidence and limits |
| --- | --- | --- |
| Registration, login, recovery, OIDC, disabled users | Static review; local tests | ModelBackend, active-user checks, neutral recovery flow, signed OIDC state/nonce/PKCE and account-link checks reviewed. Preview accounts and hosted flows not tested. |
| Business, membership, role, and location boundaries | Static review; local tests | Views scope lookups; mutation services recheck membership, permission, business, and location. No live role-pair testing. |
| POS, ordering, vouchers, inventory, purchasing, KDS/stations | Static review; local tests | Server validates order state, prices, scope, station capability, and idempotency. SQLite-specific test failures remain unresolved on PostgreSQL. |
| Payments, refunds, billing, provider callbacks | Static review; mocked tests | Provider signatures and authoritative status checks, tenant binding, locks, idempotency, and owner-only refunds reviewed. No real transactions or refunds. |
| API inputs, SQLi, XSS, CSRF, SSRF, uploads | Static review | No user-controlled raw SQL, current attacker-controlled HTML sink, or exploitable URL-fetch path found. Upload code normalizes allowed images and enforces size/pixel limits. No active payload tests. |
| WebSockets and background jobs | Static review; local tests | Session, tenant, location, and station checks are revalidated. Local SQLite mode uses in-memory Channels; Redis transport was not tested. |
| Vercel Preview runtime | Partial | Deployment identity verified. SSO blocked app access. DEBUG, response headers, database target/TLS, Redis TLS, and QStash runtime values remain unverified. |
| Dependencies | Pass with limits | No known advisories found in pinned `requirements-release.txt`; `pip check` found no broken installed requirements. Ruff found 1,070 style/lint issues. |

## Vulnerability register

### Confirmed vulnerabilities

None confirmed.

### Probable vulnerabilities

None supported by current evidence.

### Configuration-dependent risks

#### CFG-01 — Preview debug mode is unverified and shares a setting scope

- **Severity:** Medium if Preview runs with DEBUG enabled; otherwise not a finding.
- **CVSS 4.0:** Not scored; runtime exposure was not proven.
- **Affected configuration/code:** Vercel `DJANGO_DEBUG` metadata; [`config/settings.py:25`](../config/settings.py#L25), [`config/settings.py:258`](../config/settings.py#L258), [`config/settings.py:265`](../config/settings.py#L265).
- **Evidence:** Vercel lists `DJANGO_DEBUG` for Preview and Production, but the value is hidden. Django defaults DEBUG to true when the variable is unset. Secure cookies, HTTPS redirect, HSTS, and production middleware are conditional on DEBUG being false. The Preview request redirected to SSO before reaching Django.
- **Precondition and impact:** If the effective Preview value is true, Django technical error pages may expose diagnostic/source details and secure-cookie/HTTPS protections are disabled. No technical page was observed.
- **Confidence:** High for code behavior; low for effective Preview value.
- **Remediation:** Set an explicit `DJANGO_DEBUG=0` override scoped only to Preview branch `update`. Then verify with an authorized request that does not expose exception details. Do not edit the shared Production variable.
- **Regression test:** Assert deployed settings use `DEBUG=False`, secure session/CSRF cookies, HTTPS redirect, and HSTS in Preview.
- **False-positive condition:** If Preview already evaluates DEBUG to false, this risk does not apply.

#### CFG-02 — Effective database and Redis TLS settings were not verified

- **Severity:** Informational until Preview values are verified.
- **CVSS 4.0:** Not scored.
- **Affected code:** [`config/settings.py:101`](../config/settings.py#L101) for Redis URL loading, and [`config/settings.py:160`](../config/settings.py#L160), [`config/settings.py:166`](../config/settings.py#L166), [`config/settings.py:170`](../config/settings.py#L170), and [`config/settings.py:183`](../config/settings.py#L183) for PostgreSQL TLS configuration.
- **Evidence:** Preview metadata contains `DATABASE_URL`, `SUPABASE_CA_CERT`, and branch-scoped `REDIS_URL`; secret values are unavailable to this process. Django preserves URL `sslmode`/`sslrootcert` options and forces `verify-full` when the configured Vercel CA path matches the expected path. Redis clients use the configured URL; code does not force a TLS scheme.
- **Impact/precondition:** A wrong database CA/SSL mode or plaintext remote Redis URL could weaken transport protection. No such value was observed, and no connection was attempted.
- **Remediation:** Verify Preview-only database hostname/project, `sslmode=verify-full`, CA path/content, and `rediss://` scheme using a secure, read-only credential path. Do not infer values from environment-variable names.
- **False-positive condition:** Correct Preview values make this a verification gap only.

#### CFG-03 — Some environment-variable scopes include both Preview and Production

- **Severity:** Informational; no cross-environment access demonstrated.
- **Evidence:** Vercel metadata lists shared targets for `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `DJANGO_SQLITE_TEST`, `ACCOUNT_SECURITY_ENCRYPTION_KEY`, `PAYMENT_CREDENTIALS_ENCRYPTION_KEY`, `EMAIL_HOST`, `EMAIL_USE_TLS`, and `EMAIL_USE_SSL`. Values were not read. Metadata scope does not establish the value’s contents or prove a cross-environment exploit.
- **Impact/precondition:** A shared encryption key could reduce staging/production cryptographic separation; an incorrect shared debug/SQLite value could affect either runtime. No value comparison or Production access occurred.
- **Remediation:** Review values through the Vercel dashboard and prefer `update`-only Preview overrides for staging-specific security settings. Preserve Production unchanged.

#### CFG-04 — Immediate QStash wake-up lacks its Preview bypass secret

- **Severity:** Low; operational delivery delay, not a security vulnerability.
- **CVSS 4.0:** Not applicable.
- **Affected code/configuration:** [`config/settings.py:109`](../config/settings.py#L109), [`config/settings.py:110`](../config/settings.py#L110), and [`core/qstash_mail.py:27`](../core/qstash_mail.py#L27), [`core/qstash_mail.py:29`](../core/qstash_mail.py#L29), [`core/qstash_mail.py:33`](../core/qstash_mail.py#L33).
- **Evidence:** The Preview environment-variable metadata did not list `VERCEL_AUTOMATION_BYPASS_SECRET`. When QStash mail is enabled, the publisher logs the fixed `account_mail.qstash_bypass_missing` event and returns without publishing if that value is empty. The secret value itself was neither retrieved nor exposed.
- **Impact/precondition:** Immediate queue wake-ups are skipped when QStash is enabled. The five-minute scheduled sweep may still process queued mail; queue state and delivery timing were not inspected.
- **Confidence:** High for the missing variable name and code path; actual runtime branch not verified because the QStash enable value is hidden.
- **Remediation:** Add the automation bypass secret only to Preview branch `update`, then confirm an immediate publish through sanitized QStash status/category logs. Do not change the schedule or Production.
- **Regression test:** Existing `core.test_qstash_mail` tests should assert missing-secret publication is skipped without exposing the token; use mocks only.

### Informational observations

- [`docs/SECURITY.md`](SECURITY.md) still describes registration email verification as active, while current code and [`docs/STAGING-ACCEPTANCE.md`](STAGING-ACCEPTANCE.md) say it was retired. This is documentation drift, not an authentication bypass.
- `manage.py check --deploy` under synthetic local settings emitted `security.W021`: HSTS preload is not enabled. Preload is optional; no Preview response was available to assess.
- Ruff reported 1,070 existing lint findings: 925 E501, 35 I001, 29 UP017, 28 UP006, 27 F401, 17 E402, 6 UP035, 2 UP031, and 1 UP045. No fixes were applied.
- BCA SNAP timestamps are signed and parsed but freshness is not enforced. No attacker ability to create a valid provider signature or harmful replay was established; this remains defense-in-depth, not a confirmed issue.
- `templates/core/auth_field.html` marks configured form help text safe. No attacker-controlled help-text source was found. JavaScript `innerHTML` matches compare or replace server-rendered nodes; no attacker-controlled string sink was identified.

## False positives rejected

- A station QRIS access candidate was rejected. The documented `orders.view` capability is enforced again in the service and order/business scope is checked (`core/device_views.py:357-374`, `core/services.py:1701-1715`).

## Remediation status addendum — 2026-12-10

This addendum preserves the findings above and records later changes in the current, uncommitted `update` working tree. It does not describe a deployment.

| Finding | Current status | Evidence and remaining work |
| --- | --- | --- |
| CFG-01: DEBUG default | **Code fixed; Preview unverified.** | `DJANGO_DEBUG` now defaults false; only explicit affirmative values enable debug. Tests cover missing, true, false, malformed values, and strong-key requirements. Set a Preview-only `DJANGO_DEBUG=0` after checking the Preview key. The shared Vercel variable was not changed. |
| CFG-02: PostgreSQL and Redis TLS | **Code fixed; effective Preview values unverified.** | Remote PostgreSQL now requires `sslmode=verify-full`; custom CA paths must be absolute and valid. Remote Redis requires `rediss://`. Local loopback and exact Compose aliases are documented exceptions outside Vercel. No hosted connection was made. |
| CFG-03: Shared environment scopes | **Unchanged; manual review required.** | No Vercel settings were modified. Review Preview branch overrides without changing Production values. |
| QStash Preview bypass | **Safe failure behavior verified; Preview setup unverified.** | Existing publisher skips immediate dispatch with a sanitized diagnostic when its Preview-only bypass token is absent. Signature verification, retries, deduplication, and scheduled recovery remain. The earlier variable-name inventory did not list the bypass token in Preview. Configure it only in Preview for branch `update` if immediate wake-ups are required. |
| Login IP rate limiting | **Code fixed and locally tested.** | `X-Forwarded-For` is accepted only from a configured trusted direct proxy. Tests cover spoofed and malformed headers, trusted chains, and missing addresses. Proxy ingress must append the real client address or overwrite client input. |

The SQLite-only baseline findings above are superseded by the later disposable PostgreSQL/Redis full-suite result recorded in [security test results](SECURITY-TEST-RESULTS-2026-12-10.md). No hosted database, email provider, payment provider, QStash endpoint, Vercel setting, or Production resource was touched. Preview authentication, account-role browser tests, and effective hosted settings remain **NOT VERIFIED** until authorized SSO access is available.
- Payment webhooks were not treated as vulnerable based on response codes alone. Reviewed code binds callback identity and amounts, verifies provider signatures/status, locks affected rows, and applies state/idempotency checks.
- Missing timestamp freshness in BCA SNAP was not elevated: a valid signed callback is still required, and no harmful state transition from replay was demonstrated.

## Test results

### Full isolated Django suite

- **Command:** `.venv\Scripts\python.exe manage.py test --noinput`
- **Isolation:** `DJANGO_SQLITE_TEST=1`, `DJANGO_DEBUG=1`, `REDIS_URL=redis://127.0.0.1:1/15`, QStash disabled, and no Vercel runtime variables. Django used its in-memory SQLite test database and in-memory Channels. Debug email backend was console-only; output was captured. No real email or external service was contacted.

- **Ran:** 290
- **Passed:** 278
- **Failed:** 2
- **Errors:** 7
- **Skipped:** 3

The same nine cases reproduced in a focused rerun. Failures/errors were:

- `core.test_vouchers.VoucherWorkflowTests.test_pos_discount_uses_promoted_base_without_modifier_surcharge` — SQLite rejected `order_tender_payment_consistent`; cash change uses decimal arithmetic. Must rerun on PostgreSQL before classifying as an application defect.
- `core.test_account_recovery.RedisAccountCounterTests.test_redis_initializes_and_repairs_expiry_without_extending_active_window` and `core.test_stage1_operations.WorkerReplicaTests.test_progress_is_specific_to_the_named_replica` — require Redis; the isolated run intentionally had no Redis service.
- `core.test_purchasing.PurchasingConcurrencyTests.test_concurrent_counts_apply_one_variance`, `test_concurrent_deliveries_cannot_over_receive`, `core.test_refunds.RefundConcurrencyTests.test_concurrent_refunds_cannot_exceed_capture`, and `core.test_vouchers.ConcurrentVoucherTests.test_two_transactions_can_redeem_only_once` — threaded row-lock/concurrency behavior cannot be validated on SQLite; rerun with disposable PostgreSQL.
- `core.test_stage1_operations.OutboxRecoveryTests.test_failed_event_is_fenced_and_can_be_redriven_once` — SQLite test setting selects InMemory Channels, so the test’s Redis-layer failure mock is not the active transport.
- `core.test_observability.OperationalEndpointTests.test_live_readiness_checks_postgresql_and_redis` — readiness expects dependencies not present in the isolated SQLite/no-Redis setup.

No failed test proves a production exploit. PostgreSQL and Redis reruns remain necessary.

### Other checks

- `manage.py check`: **PASS**, no issues.
- `manage.py makemigrations --check --dry-run`: **PASS**, no changes detected; no migration applied.
- `manage.py check --deploy`: exit 0 with optional `security.W021` HSTS-preload warning, using ephemeral local settings only.
- `pip-audit` against pinned release requirements: **PASS**, no known vulnerabilities found. Audited pinned package list without installing or resolving dependencies.
- `pip check`: **PASS**, no broken requirements.
- Ruff: **FAIL**, 1,070 style/lint findings; no files changed.
- Secret-pattern scan of tracked files: no matching private-key, AWS access-key, or live payment-key pattern paths. This pattern scan is not a substitute for a dedicated secret scanner.
- Git working tree: clean before report creation; `.env.preview.local` remains ignored.

## Account-role and Preview runtime status

| Check | Result |
| --- | --- |
| Owner test account exists and active | NOT TESTED |
| Full Staff test account exists and active | NOT TESTED |
| Restricted Staff test account exists and active | NOT TESTED |
| Disabled User test account exists and inactive | NOT TESTED |
| Effective Preview DEBUG value | NOT TESTED |
| Effective Preview PostgreSQL project, TLS/CA | NOT TESTED |
| Effective Preview Redis endpoint/TLS | NOT TESTED |
| Immediate QStash bypass secret | NOT CONFIGURED in Preview metadata; effective publisher state depends on the hidden enable flag |
| Django response security headers | NOT TESTED; Vercel SSO response is not the Django response |

No account rows, email addresses, password hashes, tokens, or personal data were read. Code models owners through `Business.owner`, staff through `Membership`, and disabled status through `User.is_active` (`core/models.py:42-53`, `104-115`, `156-175`).

To finish the account census, provide only the **local path** to a private file outside the repository containing an existing read-only Preview database URL and CA path/certificate. The DB role needs `SELECT` on the user, business, and membership tables only. Do not paste credentials into chat. No account creation or changes are needed.

## Prioritized remediation and retest backlog

This list records the state when the original assessment was written. The remediation addendum above and test results linked there supersede completed items below.

1. Confirm Preview effective `DJANGO_DEBUG`; if not false, add an `update`-only Preview override and retest error responses. Leave Production untouched.
2. Provide the private read-only Preview DB access path. Verify project target and TLS, then report aggregate-only account-role existence/status.
3. Review the Preview-only `DATABASE_URL`, CA, and `REDIS_URL` values locally; confirm PostgreSQL `verify-full` and Redis TLS without displaying credentials.
4. Run the nine affected tests with disposable PostgreSQL and Redis. Do not use staging or Production databases for test setup.
5. Update `docs/SECURITY.md` to remove retired email-verification behavior and rerun documentation review.
6. Consider resolving Ruff findings separately; they are not confirmed vulnerabilities.

## Reproduction commands

Safe local baseline, with process-only SQLite isolation:

```powershell
$env:DJANGO_SQLITE_TEST = '1'
$env:DJANGO_DEBUG = '1'
$env:REDIS_URL = 'redis://127.0.0.1:1/15'
$env:RESEND_API_KEY = ''
$env:QSTASH_MAIL_ENABLED = '0'
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test --noinput
```

This command set is safe for local behavior checks only. It does not validate PostgreSQL row locks, Redis behavior, or effective Preview configuration.
