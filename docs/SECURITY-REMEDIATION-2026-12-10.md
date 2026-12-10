# Veyra security remediation

**Date:** 2026-12-10  
**Branch:** `update`  
**Scope:** Local repository code, tests, and documentation. No hosted configuration or data changed.

## Changes

| Concern | Root cause | Remediation | Verification |
| --- | --- | --- | --- |
| Django debug default | Missing `DJANGO_DEBUG` enabled debug pages and disabled production cookie, redirect, and HSTS settings. | Default is now false. Only explicit `1`, `true`, or `yes` enables it; parsing trims whitespace and malformed values fail closed. Non-debug mode still requires a strong secret key. | Settings tests cover missing, true, false, malformed, and missing strong key. |
| PostgreSQL TLS | Remote database URLs could omit verification or select weaker SSL modes. Custom CA paths were not checked outside the Vercel-specific branch. | Remote PostgreSQL now requires `sslmode=verify-full`. A configured CA path must be absolute and load as a valid certificate. Existing Vercel Supabase PEM validation and temporary-file handling remain. Local loopback and the non-Vercel Compose `postgres` service alias remain local exceptions. | Tests cover verified and insecure remote modes, valid/missing/invalid CA certificates, and local settings. |
| Redis TLS | Remote Redis URLs were accepted without enforcing TLS. | Redis URLs are parsed at startup. Remote Redis requires `rediss://`; Vercel rejects plaintext Redis even for loopback. Plain local transport is limited to loopback or the non-Vercel Compose `redis` service alias. Validation errors never include the URL. | Tests cover remote TLS, plaintext rejection, local exceptions, malformed URLs, and credential-safe errors. |
| Login rate-limit IP | Login keys used only `REMOTE_ADDR`. Proxies could collapse clients into one bucket; blindly trusting `X-Forwarded-For` would let clients spoof addresses. | Forwarded addresses are considered only when the direct peer matches `VEYRA_TRUSTED_PROXY_IPS`. The proxy chain is walked from the trusted side. Malformed chains fall back to the peer; missing/invalid peers use the shared `unknown` bucket. | Tests cover spoofed headers, trusted proxy chains, malformed headers, and missing/invalid peers. |
| Immediate QStash wake-up | Preview requires the Vercel protection bypass header. Without its Preview-only token, an immediate wake-up cannot reach the protected endpoint. | Existing publisher safely skips immediate publish and emits a fixed sanitized event when the Preview token is missing. Signature verification, deduplication, retry settings, and scheduled recovery remain intact. No token is mandatory in local development. | Existing QStash tests cover missing/present token, secret redaction, Production exclusion, publishing, and signature verification. |

## Broader source review

Reviewed authentication and sessions, password recovery, Google OIDC, disabled-account handling, tenant and location permissions, payment initiation and callbacks, replay controls, device pairing, WebSockets, QStash, CSRF, XSS sinks, SQL, outbound requests, uploads, and security headers. No additional exploitable source defect was confirmed. This is static review plus local tests, not a live penetration test.

## Deployment follow-up

- Configure `DJANGO_DEBUG=0` in Vercel Preview, branch `update`, after confirming the Preview environment uses a strong `DJANGO_SECRET_KEY`. Do not alter the shared Production setting.
- Confirm Preview PostgreSQL uses `sslmode=verify-full` and its valid Supabase CA. Confirm Preview Redis uses `rediss://`.
- Configure `VERCEL_AUTOMATION_BYPASS_SECRET` only in Preview for branch `update` if immediate QStash wake-ups are needed. The five-minute schedule remains the fallback. Do not weaken Vercel Deployment Protection.
- Obtain authorized protected-Preview access before checking effective runtime settings, Django response headers, or role-based browser workflows. The previous assessment was blocked by Vercel SSO; no bypass was attempted.

No database migration is required. No email, payment, or provider request was sent. No deployment, commit, push, or hosted database operation occurred.

## Test evidence

See [the test-results record](SECURITY-TEST-RESULTS-2026-12-10.md) for exact totals, commands, lint results, and infrastructure boundaries.
