# Veyra security verification results

**Date:** 2026-12-10  
**Branch:** `update`

## Automated checks

| Check | Result |
| --- | --- |
| Full Django suite on disposable PostgreSQL and Redis | PASS: 303 tests, 303 passed, 0 failed, 0 errors, 0 skipped; 389.357 seconds |
| Focused configuration, TLS, proxy-IP, and QStash suite | PASS: 30 tests, 30 passed, 0 failed, 0 errors, 0 skipped; 7.657 seconds |
| `manage.py check` | PASS; no issues |
| `manage.py makemigrations --check --dry-run` | PASS; no changes detected |
| `pip-audit -r requirements-release.txt --disable-pip --no-deps --desc off --progress-spinner off` | PASS; no known vulnerabilities in audited pinned direct requirements |
| `pip check` | PASS; no broken requirements |
| Ruff full-repository check | FAIL; 1,069 style findings, mostly line length. New standalone security helper and test modules pass Ruff. No broad autofix was applied. |

The earlier SQLite baseline was 278 passed, 2 failed, 7 errors, and 3 skipped. SQLite and absent Redis caused backend-dependent failures. The final PostgreSQL/Redis run below is the authoritative full-suite result.

## Isolation

Full tests use only a uniquely named local Docker network and two newly created containers. PostgreSQL and Redis data live on container tmpfs; no named or existing volume is mounted. Host ports bind to `127.0.0.1`. Django receives explicit loopback URLs, `DJANGO_SQLITE_TEST=0`, `DJANGO_DEBUG=1`, the console email backend, and QStash disabled. Django's test runner creates and removes its own disposable test database. Sydney Supabase, Upstash, SMTP, payments, QStash, Vercel, and Production are not targets.

## Remaining limits

- Preview runtime values and protected browser/API workflows remain unverified because SSO blocked the earlier authorized Preview request. No protection bypass was attempted.
- Ruff has existing repository-wide findings; only security-relevant and new-code lint was addressed.
- Dependency audit covered pinned direct requirements with `--no-deps`; it did not resolve or install packages.

No migrations were applied to a hosted database. No schema migration is pending from these code changes.
