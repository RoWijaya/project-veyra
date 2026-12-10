# SECURITY AUDIT

## Application Assessment & Remediation Report

**VEYRA** | Restaurant & Retail POS SaaS  
**Classification:** TECHNICAL REPORT  
**Prepared for:** Academic project evaluation  
**Assessment date:** 10 December 2026  
**Remediation date:** 10 December 2026  
**Report version:** 1.0  
**Repository:** Veyra | branch `update`  
**Assessment baseline:** `8a53bea5740d257d18eba206e81d52265473cd16`  
**Current repository commit:** `c8c89fe2b9e552d39d0e786462ff6d6b1908f0eb` - `Security Patches and Fixes`.

---

## Contents

1. Executive Summary
2. Project and Technical Overview
3. Security Assessment Methodology
4. Security Scope
5. Findings Before Remediation
6. Security Fixes and Implementation
7. Security Testing and Verification
8. Before-and-After Security Comparison
9. Remaining Risks and Limitations
10. Conclusion
11. Appendix

<!-- REPORT BODY -->

# 1. Executive Summary

Veyra is a multi-tenant restaurant and retail point-of-sale application. This assessment examined its current source tree, deployment configuration evidence, and security tests. The work began after a Preview security review found unsafe configuration defaults and gaps in how remote data-service transport and login rate-limit client addresses were validated.

No confirmed exploitable application vulnerability was established in the reviewed code. Four configuration or operational concerns were recorded: DEBUG defaulted on when unset; PostgreSQL and Redis TLS requirements were not consistently enforced by code; Vercel environment-variable scopes included both Preview and Production without proving that their values matched; and immediate QStash wake-ups could be skipped when a Preview-only deployment-protection bypass token was absent. The last item affects delivery timing, not authorization.

The remediation makes production-safe defaults explicit, requires full certificate verification for remote PostgreSQL, requires TLS for remote Redis, and limits forwarded client-IP use to configured trusted proxies. Regression tests cover these behaviors. Existing QStash signature checks, deduplication, retries, and safe missing-token behavior remain intact.

The final full Django suite passed **303 of 303 tests** against disposable PostgreSQL and Redis. Django system checks, migration drift checks, dependency checks, and targeted security tests passed. A full-repository Ruff run still reports 1,069 style findings, mostly line length; new security helper and test modules pass Ruff.

**Overall status: code remediation verified locally; not a deployment certification.** Vercel SSO blocked authenticated Preview testing. Effective Preview secrets and service settings remain unverified. Production was not accessed or tested. No migration, deployment, email, payment, or provider action occurred.

### Outcome snapshot

| Measure | Result |
| --- | --- |
| Confirmed exploitable findings | 0 |
| Configuration-dependent concerns | 2; code safeguards added, hosted values remain unverified |
| Operational / environment-scope observations | 2; safe behavior documented, manual Preview review remains |
| Full Django suite | 303 passed | 0 failed | 0 errors | 0 skipped |
| Hosted Preview / Production testing | Preview partial | Production not tested |

# 2. Project and Technical Overview

Veyra uses Django 6.1.3 for its web application, authentication, business logic, and data access. PostgreSQL stores users, memberships, locations, orders, stock, payment records, and durable account-mail delivery state. Redis supports Channels and other transient operational functions. The ASGI application serves browser and real-time workflows. The deployment target reviewed here is Vercel Preview on branch `update`.

The authentication model supports password login and Google OpenID Connect. Django sessions carry browser authentication. A business owner or active staff membership supplies tenant access; location grants and action permissions further restrict access. POS, order, kitchen/station, inventory, and payment operations use server-side authorization and state checks. Payment provider callbacks are authenticated and reconciled against the original transaction.

QStash can send a signed HTTP wake-up to a bounded Django account-mail processor. Existing database claims and leases coordinate queue processing; a scheduled sweep provides recovery. SMTP handles configured mail delivery. The integration is intended for password-recovery mail after permanent removal of email verification.

```mermaid
flowchart LR
    B[Browser and POS clients] --> V[Vercel Django application]
    V --> P[(PostgreSQL)]
    V <--> R[(Redis and Channels)]
    Q[Upstash QStash] -->|Signed bounded callback| V
    V -->|Password-recovery mail| S[SMTP]
    Pay[Payment providers] -->|Signed callbacks| V
    V -->|Checkout requests| Pay
```

The application is multi-tenant: business identity is not authorization by itself. Views and services resolve the user's owner or membership relationship, scope records by business and applicable locations, and recheck authorization during sensitive mutations. WebSocket connections use authenticated sessions or signed guest/device capabilities and validate current access.

# 3. Security Assessment Methodology

The assessment combined source review, security-focused regression tests, the existing Django test suite, dependency checks, and a limited Preview reachability check. It used the repository's pentest-agent assets as review guidance. The installed suite exposed its assessment workflows as prompt assets; it did not provide an executable `/sast` command. Semgrep, CodeQL, Bandit, Safety, and Nuclei were unavailable in the local environment.

Manual review followed authentication, authorization, and untrusted data through relevant code. It covered login and password recovery, Google OIDC validation, tenant/location checks, payment initiation and provider callbacks, device pairing, WebSockets, QStash signature validation, uploads, templates, raw SQL, outbound requests, and security headers. No speculative issue was promoted to a finding.

Automated verification used Python 3.14.7 with Django 6.1.3. The full suite ran on a unique local Docker network with disposable PostgreSQL and Redis containers. Their data directories used tmpfs, the host ports bound to loopback, and no existing volumes were mounted. Django used explicit local service URLs, `DJANGO_SQLITE_TEST=0`, `DJANGO_DEBUG=1`, a console-only email backend, and QStash disabled. Test output was captured and summarized; no hosted services were targeted.

Dependency auditing checked pinned direct requirements with `pip-audit --no-deps`; it did not resolve or install dependencies. `pip check` inspected the existing environment. Ruff ran across the repository and on the new helper/test modules.

One unauthenticated `GET /` to the identified Preview deployment returned HTTP 302 to Vercel SSO. The redirect was not followed. No authentication bypass was attempted. Vercel variable names/scopes were inspected without retrieving secret values. No authenticated Preview workflow, runtime setting, or database record was inspected in this assessment.

# 4. Security Scope

| Surface | Review performed | Assurance limit |
| --- | --- | --- |
| Authentication and sessions | Source review and full-suite tests for password, Google OIDC, active accounts, and session checks | No authenticated Preview browser test |
| Account recovery | Queue, token, retry and rate-limit paths reviewed; regression suite executed | No real email sent |
| Tenant and location authorization | Views, services, membership permissions, location scope, and WebSocket authorization reviewed; full suite executed | No cross-role hosted session comparison |
| POS, orders, kitchen and inventory | Mutation paths, state checks, service-level authorization and location scope reviewed | No live business data used |
| Payments and webhooks | Provider signature, identity binding, amount/status reconciliation, locks and idempotency reviewed; full suite executed | No live charge, refund, or provider callback |
| API and WebSockets | Route authorization and session/capability revalidation reviewed | No live authenticated socket test |
| Redis, PostgreSQL and QStash | URL/security configuration, queue claims, signature checks and retry behavior reviewed; local service-backed tests executed | No hosted provider request or effective Preview secret inspection |
| Web security and uploads | CSRF, template sinks, upload validation, path handling, SQL and outbound requests reviewed | No active attack testing |
| Dependencies | Pinned direct requirements audited; installed dependency consistency checked | Audit used `--no-deps` |
| Vercel Preview | Deployment identity and variable metadata reviewed; one bounded unauthenticated request | SSO prevented application access; effective values remain unknown |
| Production | Not accessed | No Production data or configuration examined |

# 5. Findings Before Remediation

The findings below preserve the distinctions from the initial assessment. None was confirmed as an exploitable security vulnerability against a real user. Configuration values were hidden and were not inferred from variable names.

## CFG-01 - DEBUG enabled by default

**Severity:** Medium if deployed with the variable missing; runtime exposure not proven.  
**Component:** `config/settings.py`.  
**Root cause:** `DJANGO_DEBUG` defaulted to true. In that mode Django may expose technical error pages and skips production-only secure-cookie, HTTPS redirect, and HSTS settings.  
**Evidence:** Source default was true. Vercel metadata showed the setting scoped to Preview and Production, but its value was not available. The Preview request reached SSO before Django.  
**Impact and preconditions:** A deployed runtime with effective DEBUG true could reveal diagnostic details and weaken transport/session protections. No technical error page was observed.  
**Confidence:** High in code behavior; unknown effective Preview value.

## CFG-02 - Remote database and Redis TLS were not enforced consistently

**Severity:** Informational until remote values are verified; potential transport risk if misconfigured.  
**Component:** `config/settings.py`, PostgreSQL and Redis clients.  
**Root cause:** PostgreSQL accepted URL SSL modes without requiring `verify-full` for remote hosts; Redis used the configured URL without rejecting remote plaintext `redis://`.  
**Evidence:** Preview metadata listed database, CA, and Redis variables. Values were not retrieved, so no insecure hosted endpoint was demonstrated.  
**Impact and preconditions:** Misconfigured remote transport could expose service traffic or credentials in transit. No database or Redis connection was made during the original Preview assessment.  
**Confidence:** High in configuration behavior; no proof of deployed misconfiguration.

## CFG-03 - Preview and Production variable scopes overlap

**Severity:** Informational; no cross-environment access demonstrated.  
**Component:** Vercel environment configuration.  
**Root cause:** Metadata listed some environment-variable names with Preview and Production scopes. Scope metadata does not prove equal values.  
**Evidence:** Names/scopes only were inspected; secret values were not read.  
**Impact and preconditions:** A shared staging/production key or inappropriate debug value could reduce environment separation. No actual value comparison or Production access occurred.  
**Confidence:** High that scopes overlap; no evidence of shared secret values.

## CFG-04 - Missing Preview bypass can delay immediate QStash work

**Severity:** Low operational risk; not an authorization vulnerability.  
**Component:** `core/qstash_mail.py` and Preview configuration.  
**Root cause:** A protected Preview callback needs a Vercel automation bypass header. The earlier variable-name inventory did not list `VERCEL_AUTOMATION_BYPASS_SECRET`.  
**Evidence:** Existing code skips publish and emits a fixed sanitized event if the secret is missing. The five-minute scheduled sweep remains a recovery path. The hidden QStash enable value was not verified.  
**Impact and preconditions:** Immediate queue processing may be skipped, delaying delivery until a scheduled callback processes the queue. Queue state was not read in this assessment.  
**Confidence:** High for code path; actual Preview setting remains unverified.

## False positives and observations rejected

- A station QRIS authorization candidate was rejected: the `orders.view` capability is checked again in the service, and order/business scope is enforced.
- A signed BCA SNAP timestamp lacks a freshness check, but no attacker ability to forge a valid signature or cause a harmful replay was established. This remains defense-in-depth, not a confirmed finding.
- Static review found a `safe` help-text render and server-rendered `innerHTML` comparisons. No attacker-controlled source was found for either sink.
- Vercel variable scope overlap was not reported as a confirmed exposure because the values were not read or compared.

# 6. Security Fixes and Implementation

## 6.1 Safe Django runtime defaults

`config/settings.py` now defaults `DJANGO_DEBUG` to false. Boolean parsing trims whitespace and only accepts explicit affirmative values (`1`, `true`, `yes`); missing, false, or malformed values do not turn DEBUG on. Non-debug mode retains its strong-secret-key requirement and existing host, CSRF, cookie, HTTPS, and HSTS checks. `.env.example` explicitly enables DEBUG only for local development.

Regression tests verify missing, true, false, malformed, and missing-strong-key behavior. Hosted environment variables were not changed. Preview still needs explicit review because a configured value can override the safe default.

## 6.2 PostgreSQL certificate verification

Remote PostgreSQL hosts now require `sslmode=verify-full`. When `sslrootcert` is configured, startup checks that the path is absolute and that Python's TLS context can load the certificate. Missing, relative, or invalid custom CA files fail with a sanitized error. Existing Vercel Supabase PEM validation and temporary CA-file behavior remain unchanged. Loopback and the exact non-Vercel Compose `postgres` alias are the documented local-development exceptions.

Tests use valid system CA material in temporary files and cover missing/invalid files and weaker remote SSL modes. No certificate content or database URL appears in test output.

## 6.3 Remote Redis TLS

`REDIS_URL` is parsed at startup. Remote Redis must use `rediss://`. Vercel rejects plaintext Redis even for loopback; local development can use loopback Redis. The exact Compose service alias `redis` is permitted only outside Vercel. Malformed URLs and invalid ports fail with generic messages that do not echo credentials.

Tests cover secure remote URLs, insecure remote URLs, local loopback, the Compose alias, Vercel rejection, malformed ports, and secret-safe errors. Existing Upstash TLS usage remains compatible.

## 6.4 Trusted client-IP selection for login throttling

Login attempts previously keyed rate limits from `REMOTE_ADDR` only. The new `core.client_ip.client_ip` helper considers `X-Forwarded-For` only when the direct peer belongs to `VEYRA_TRUSTED_PROXY_IPS`. It walks a validated chain from the trusted side and picks the first untrusted address. If the peer is missing/invalid, a header is malformed, or the chain contains only trusted addresses, selection fails safely to the direct peer or shared `unknown` bucket.

`core/views.py` uses the helper when constructing the existing hashed login attempt key. Throttling thresholds and authentication behavior are unchanged. Proxy ingress must append the real client address or overwrite client-supplied forwarding headers; arbitrary XFF input is never trusted directly.

Regression tests cover spoofing from an untrusted peer, normal trusted proxy chains, malformed headers, all-trusted chains, and missing/invalid peer addresses.

## 6.5 QStash safe fallback retained

The QStash publisher already had the required safe behavior, so no QStash application code changed in this remediation. A missing Preview bypass token prevents an unusable publish attempt and logs a fixed event without the token. Present-token publishing retains the forwarded bypass header, QStash signature verification, fixed request body, retries, timeout, and deduplication. The scheduled queue sweep remains available. The token is read only when Preview branch `update` is active; it is not mandatory for local operation.

Existing QStash regression tests cover missing/present configuration, Production exclusion, redaction, signature verification, and publish parameters. No QStash message was published during this work. Configure the bypass token only in Preview if immediate wake-ups are required.

## 6.6 Documentation and compatibility

`.env.example`, `docs/ENVIRONMENT.md`, and `docs/SECURITY.md` now describe the secure defaults, local transport exceptions, TLS requirements, trusted-proxy boundary, immediate registration behavior, and Preview-only QStash setup. No model or schema changes were made. No migration is required. Password recovery, Google OIDC, session checks, role permissions, payment protections, tenant isolation, and QStash verification remain.

# 7. Security Testing and Verification

## Results table

| Test | Before remediation | After remediation | Evidence |
| --- | --- | --- | --- |
| Full Django suite | SQLite: 278 passed, 2 failed, 7 errors, 3 skipped | PostgreSQL + Redis: **303 passed, 0 failed, 0 errors, 0 skipped** | Disposable local Docker services; full test log summarized |
| DEBUG configuration | Unset default enabled DEBUG | Missing/false/malformed stay false; explicit true is tested | `config/test_database_tls.py` |
| PostgreSQL TLS/CA | Remote mode not enforced; custom CA path not validated | Remote requires `verify-full`; valid, missing, invalid CA and weaker modes tested | `config/test_database_tls.py`, `core/test_security_configuration.py` |
| Redis URL/TLS | Remote plaintext URLs were accepted | Remote plaintext rejected; local and Compose exceptions tested | `core/test_security_configuration.py` |
| Login proxy IP | Login used only raw `REMOTE_ADDR` | Trusted-chain, spoof, malformed, all-trusted, and missing-peer cases tested | `core/test_client_ip.py` |
| Authentication, tenant, POS, inventory, payment and webhook tests | Same pre-remediation test suite | Included in full 303-test suite; all passed | Django full-suite result; no separate per-area counts collected |
| QStash | Existing suite covered signature and publisher behavior | Existing tests passed within the 30-test focused suite; no provider call made | `core/test_qstash_mail.py` |
| Django system checks | PASS before remediation | PASS after remediation; no issues | `manage.py check` |
| Migration drift | No schema change expected | PASS; no changes detected | `manage.py makemigrations --check --dry-run` |
| Dependency audit | No known vulnerable pinned direct requirements | PASS; no known vulnerabilities with `--no-deps` | `pip-audit -r requirements-release.txt ...` |
| `pip check` | No broken requirements | PASS | Existing Python environment |
| Ruff | 1,070 findings in the original report | 1,069 full-repo style findings; new standalone security helper/test modules pass | Ruff; no broad autofix |
| Preview runtime | SSO blocked access | Still unverified | One unauthenticated request returned 302 to Vercel SSO |
| Production | Not tested | Not tested | No Production access |

The initial SQLite failures reflected missing PostgreSQL/Redis behavior: decimal constraints and row-lock/concurrency cases require PostgreSQL; Redis-layer cases require Redis; the in-memory Channels backend did not match a Redis failure mock. The later disposable PostgreSQL/Redis suite passed all tests. This supports an environment-specific explanation for that earlier run, not a claim that SQLite supports those production semantics.

## Test environment and isolation

The full suite used unique container names and a unique Docker network. PostgreSQL 17 and Redis 7 data lived on tmpfs. Only loopback host ports were published. The Django process received local PostgreSQL and Redis endpoints; it did not receive Supabase, Upstash, Vercel, SMTP, or QStash credentials. `DJANGO_SQLITE_TEST=0` ensured PostgreSQL-backed tests. `DJANGO_DEBUG=1` selected the local console email backend; QStash was disabled. Django's test runner created and removed its isolated test database. The containers and network were stopped and removed after the run.

## Django and migration checks

`manage.py check` found no issues. `manage.py makemigrations --check --dry-run` reported no changes. These code-only fixes do not require a migration. No hosted migration was run.

# 8. Before-and-After Security Comparison

| Control | Before | After | Status |
| --- | --- | --- | --- |
| DEBUG default | Unset meant debug enabled | Unset and malformed mean debug disabled | Code fixed; Preview value unverified |
| Remote PostgreSQL | SSL mode was accepted as configured | Remote requires hostname-verifying TLS; configured CA must load | Code fixed; Preview target unverified |
| Remote Redis | Scheme was not restricted by application startup | Remote TLS required; Vercel plaintext rejected | Code fixed; Preview URL unverified |
| Login rate-limit identity | Direct peer only; proxy users could share a counter | Trusted proxy chain resolved with fail-closed fallbacks | Code fixed and tested |
| Immediate QStash delivery | Missing bypass meant no usable wake-up | Safe skip diagnostic and scheduled recovery remain | Behavior tested; Preview token setup unverified |
| Full test suite | SQLite: 278 pass, 2 fail, 7 errors, 3 skipped | Disposable PostgreSQL/Redis: 303 pass, no failures/errors/skips | Backend-complete local run passed |
| Confirmed exploitable issues | None confirmed | None confirmed by this assessment | No certification claim |

The four original CFG items are not four confirmed vulnerabilities. CFG-01 and CFG-02 were code/configuration risks; CFG-03 was a scope observation; CFG-04 was an operational delay. Current code mitigates the application-side portions, while hosted configuration checks remain open.

# 9. Remaining Risks and Limitations

1. **Preview values are unverified.** The effective `DJANGO_DEBUG`, PostgreSQL host/TLS/CA, Redis endpoint/TLS, and QStash settings were not retrieved. Secret values remain private.
2. **Vercel SSO blocked authenticated tests.** The unauthenticated root request returned 302. No bypass or unauthorized authentication was attempted. Owner, full-staff, restricted-staff, and disabled-account flows were not tested in Preview.
3. **Preview manual configuration remains.** Review an `update`-only `DJANGO_DEBUG=0`; verify a strong Preview secret key; verify PostgreSQL `verify-full` and valid CA; verify Redis `rediss://`. If immediate QStash wake-ups are required, configure `VERCEL_AUTOMATION_BYPASS_SECRET` for Preview branch `update`. Do not change the scheduled sweep or Production.
4. **Production was not tested or touched.** This report makes no statement about Production runtime configuration or data.
5. **Email verification is intentionally absent.** Password registration does not prove ownership of the submitted email address. This can permit mistyped or unverified addresses to be registered; the product owner accepted this prior design decision. Google OIDC still checks Google's signed verified-email claim.
6. **MFA is intentionally absent.** Password and Google sign-in remain, with session, rate-limit, and permission checks. Privileged users do not have an application MFA layer; this remains a residual account-takeover risk to document and manage.
7. **External services were not exercised.** No real SMTP message, payment, refund, QStash publish, or hosted callback was made. QStash tests use mocks and local signature verification.
8. **Ruff remains red.** The repository reports 1,069 style findings; this remediation did not attempt unrelated cleanup.
9. **Static review is not exhaustive.** Semgrep, CodeQL, Bandit, Safety, Nuclei, authenticated browser tests, and independent penetration testing were not available or not run.

# 10. Conclusion

The application-side remediation closes the identified configuration defaults and client-IP trust gaps without changing tenant authorization, payment rules, account-recovery logic, or QStash signature verification. All 303 tests passed in a local PostgreSQL/Redis-backed run. No schema migration was needed.

The result is a **locally verified remediation candidate**, not a security certification or a verified deployment. The remaining release gate is authorized Preview verification of branch-specific settings and authenticated workflows. Keep Production untouched while doing that review. Do not claim the hosted application is ready until the Preview checks are complete.

# 11. Appendix

## A. Tools and versions

| Tool | Version or result |
| --- | --- |
| Python test runtime | 3.14.7 |
| Django | 6.1.3 |
| PostgreSQL test service | 17 Alpine; disposable container |
| Redis test service | 7 Alpine; disposable container |
| `pip-audit` | No known vulnerabilities in pinned direct requirements; `--no-deps` |
| `pip check` | No broken requirements |
| Ruff | 1,069 full-repository findings; new security helper/test modules pass |
| Pentest Agents Suite | Local assets reviewed; SAST workflow was not exposed as an executable CLI command |

Semgrep, CodeQL, Bandit, Safety, and Nuclei were unavailable. No active attack tooling was run.

## B. Commands executed

```text
.\.venv\Scripts\python.exe manage.py test --noinput
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe -m pip_audit -r requirements-release.txt --disable-pip --no-deps --desc off --progress-spinner off
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m ruff check . --statistics
.\.venv\Scripts\python.exe -m ruff check config/security_settings.py core/client_ip.py core/test_client_ip.py core/test_security_configuration.py
git diff --check
```

The full-suite command used process-only local service URLs and safe test settings described in Section 7. No database password, secret, certificate content, environment value, or personal account data is included here.

## C. Migration, Git, and deployment status

- Migration drift check: no changes detected. No migration file was created or applied.
- Branch: `update`.
- Current `update` HEAD: `c8c89fe2b9e552d39d0e786462ff6d6b1908f0eb` - `Security Patches and Fixes`; it matches `origin/update`.
- Remediation code is included in that commit. This report's Markdown and PDF are uncommitted artifacts.
- No deployment was performed or verified during report generation.
- Production: not accessed or modified.

## D. Relevant project references

1. `docs/SECURITY-ASSESSMENT-PREVIEW-2026-12-10.md` - original findings and remediation status addendum.
2. `docs/SECURITY-REMEDIATION-2026-12-10.md` - concise code remediation record.
3. `docs/SECURITY-TEST-RESULTS-2026-12-10.md` - exact test and tooling outcomes.
4. `config/settings.py`, `config/security_settings.py` - runtime security configuration and validators.
5. `core/client_ip.py`, `core/views.py` - trusted-proxy client-IP selection and login throttling.
6. `config/test_database_tls.py`, `core/test_security_configuration.py`, `core/test_client_ip.py` - regression tests.
7. `core/test_qstash_mail.py`, `core/qstash_mail.py`, `core/qstash_views.py` - existing QStash publish and signature-verification behavior.
8. `docs/ENVIRONMENT.md`, `docs/SECURITY.md`, `docs/permissions.md`, `docs/REALTIME.md`, `docs/PAYMENTS.md` - configuration and security design references.

## E. Acronyms

| Term | Meaning |
| --- | --- |
| ASGI | Asynchronous Server Gateway Interface |
| CSRF | Cross-Site Request Forgery |
| IDOR | Insecure Direct Object Reference |
| MFA | Multi-Factor Authentication |
| OIDC | OpenID Connect |
| POS | Point of Sale |
| TLS | Transport Layer Security |
| XFF | `X-Forwarded-For` HTTP header |
