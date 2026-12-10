# Veyra engineering baseline

**Assessment date:** 10 December 2026  
**Branch:** `update`  
**Commit:** `c8c89fe2b9e552d39d0e786462ff6d6b1908f0eb` (`Security Patches and Fixes`)

This baseline records the repository before this mission's changes. No application code or documentation had been changed in this run when this file was created. The existing untracked `docs/VEYRA-SECURITY-AUDIT-AND-REMEDIATION-REPORT.md` was present and is preserved.

## Existing product evidence

Veyra is a Django multi-tenant POS and restaurant operations application. The repository already contains implementation and dated evidence for business membership and permissions, catalog, signed guest ordering, POS, kitchen/bar stations, purchasing and inventory, tenant payment adapters, subscription billing, WebSockets, outbox delivery, account mail, and worker operations. Current feature classifications and evidence are in [FEATURE-STATUS.md](FEATURE-STATUS.md), [PRODUCT-FEATURE-AUDIT.md](PRODUCT-FEATURE-AUDIT.md), and [FEATURE-IMPLEMENTATION-REGISTER.md](FEATURE-IMPLEMENTATION-REGISTER.md).

The latest security record describes hardened debug defaults, PostgreSQL certificate verification, remote Redis TLS enforcement, trusted proxy address handling, and safe Preview QStash fallback. It also records that Preview runtime settings remain unverified because the protected request reached SSO. See [security assessment](SECURITY-ASSESSMENT-PREVIEW-2026-12-10.md) and [remediation record](SECURITY-REMEDIATION-2026-12-10.md).

## Known release limits before this run

- Live Midtrans, BCA SNAP, Google consent, hosted SMTP delivery, private media storage, physical printer output, and hosted WebSocket acceptance require approved external verification.
- BCA QRIS initiation is intentionally gated pending provider approval. No live financial operation is authorized by this assessment.
- MFA and email verification were previously removed by product decision. Password, account-active, permission, session, and rate-limit protections remain; deployments must accept the resulting account-assurance tradeoff.
- Vercel Preview configuration and authenticated owner/staff workflows remain unverified. No Production configuration or data may be inspected or changed.
- Earlier dated test evidence reports 303 passing Django tests on disposable PostgreSQL and Redis. This run must re-establish that result; it is not treated as current until rerun.

## Verification plan

The baseline plan was completed after this snapshot: all 303 Django tests passed on unique disposable PostgreSQL and Redis; system checks and migration drift passed. The full result and limits are in [TESTING.md](TESTING.md#full-suite-revalidation-2026-12-10). No hosted database, Upstash, SMTP, payment provider, QStash, Vercel, or Production was contacted.

