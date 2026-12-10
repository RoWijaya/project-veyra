# Veyra production-readiness audit

**Assessment date:** 10 December 2026  
**Branch:** `update`  
**Assessment mode:** Local source, documentation, and disposable-test review. No hosted or Production access.

## Verdict

**READY AFTER BLOCKERS.** The local application has broad workflow tests and layered tenant/payment controls. Production readiness is not established until hosted configuration, providers, operational recovery, and external workflows pass the manual gates below.

## Findings and gates

| Priority | Finding or gate | Evidence and action |
| --- | --- | --- |
| Release blocker | Hosted Preview/Production configuration is unverified. | Vercel SSO blocked the earlier Preview check. Verify values in the provider UI without disclosing them; separate Preview and Production scopes. |
| Release blocker | Live payment acceptance is incomplete. | Midtrans tenant/platform paths have simulated coverage. Obtain approved sandbox merchant access and verify signed callback, amount, replay, settlement, refunds where supported, and reconciliation. BCA QRIS initiation stays gated until provider contract approval. |
| High | Account assurance changed by product decision. | Email verification and MFA are removed. Confirm owners accept password-only assurance or define a future reviewed control before admitting sensitive data. Do not restore via hidden bypass. |
| High | Hosted mail and job delivery need acceptance. | Test the Preview-only account-mail queue with a dedicated inbox, QStash signature, retries, duplicate delivery and worker alerts. Do not use customer mail. |
| High | Recovery objectives and monitoring need operator proof. | Complete a restore drill, approve RPO/RTO, verify alerts for each worker and queue, and document incident ownership. |
| Medium | Google and storage integrations remain simulated. | Verify exact OAuth callback/consent and private bucket access under approved test credentials. |
| Medium | Physical printing and full accessibility remain open. | Verify an approved station agent and printer; complete screen-reader and physical-device acceptance. |
| Low | Repository-wide Ruff findings remain. | Existing full check reports many style findings. Triage separately; do not mass-autofix this release. |
| Advisory | Django deployment check reports `security.W021`. | HSTS preload is not enabled. Review with the domain owner before adding a domain to the browser preload list. |

## Security posture

Current code includes fail-closed non-debug configuration, verified remote PostgreSQL TLS, remote Redis TLS requirements, trusted-proxy validation, scoped tenant permissions, signed payment callbacks, idempotent payment processing, and sanitized diagnostics. See [Security](SECURITY.md), [security remediation](SECURITY-REMEDIATION-2026-12-10.md), and [test results](SECURITY-TEST-RESULTS-2026-12-10.md).

No additional exploitable source defect is claimed by this report. Static review and automated tests are not a live penetration test or independent assurance.

## Verification boundary

This run re-established the full local Django suite on unique disposable PostgreSQL and Redis services. Exact totals, checks, and environment are recorded in [Testing](TESTING.md) and [security test results](SECURITY-TEST-RESULTS-2026-12-10.md). No hosted DB, Production, live email, payment, or external provider was contacted.

## Manual acceptance sequence

1. Review exact commit and isolated Preview environment scopes.
2. Verify database/Redis TLS and Django secure settings.
3. Run reviewed migration plan against the named staging database only.
4. Test owner, full staff, restricted staff, and disabled account workflows with isolated fixtures.
5. Verify account recovery, queue processing, SMTP acceptance and alerting with a dedicated test inbox.
6. Verify each enabled payment integration only in its approved sandbox; no real transaction.
7. Test WebSockets, worker failure recovery, backups, restore, and rollback.
8. Obtain release approval before Production changes.

