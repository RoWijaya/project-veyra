# Veyra security verification results

**Date:** 2026-12-10  
**Branch:** `update`

## Automated checks

| Check | Result |
| --- | --- |
| Full Django suite on disposable PostgreSQL and Redis | PASS: 303 tests, 303 passed, 0 failed, 0 errors, 0 skipped; 456.651 seconds; Python 3.14.7, Django 6.1.3 |
| Focused configuration, TLS, proxy-IP, and QStash suite | PASS: 30 tests, 30 passed, 0 failed, 0 errors, 0 skipped; 7.657 seconds |
| `manage.py check` | PASS; no issues |
| `manage.py check --deploy` | PASS; one advisory remains: `security.W021` (HSTS preload not enabled). Preload was not enabled without domain-owner approval. |
| `manage.py makemigrations --check --dry-run` | PASS; no changes detected |
| Disposable `migrate --noinput` and `showmigrations --plan` | PASS; 62 migrations applied, 0 pending, disposable database only |
| `manage.py check_realtime` | PASS; actual Redis Channels group delivery |
| `manage.py check_staging_web` | PASS with a local Uvicorn process; PostgreSQL and Redis readiness responded |
| `manage.py check_operational_queues` | PASS; empty disposable queues, no terminal failures |
| `pip-audit` | Not available in the current environment; no scan rerun. A prior pinned-direct scan is recorded below as historical evidence. |
| `pip check` | PASS; no broken requirements |
| Ruff full-repository check | FAIL; 1,069 style findings, mostly line length. No broad autofix was applied. |

An initial run with `DJANGO_DEBUG=0` used production-style redirects and produced broad test-client failures. That run was discarded; no source changes were made between attempts. The authoritative suite used the project's test mode (`DJANGO_DEBUG=1`, `DJANGO_SQLITE_TEST=0`) with console mail, PostgreSQL and Redis. The earlier SQLite baseline was 278 passed, 2 failed, 7 errors, and 3 skipped; it is not the final result.

## Isolation

Full tests use a uniquely named local Docker Compose project and two new containers. PostgreSQL and Redis data live on container tmpfs; no named or existing volume is mounted. Random host ports bind to `127.0.0.1`. Django receives explicit loopback URLs, `DJANGO_SQLITE_TEST=0`, `DJANGO_DEBUG=1`, console email, and blank/disabled provider settings. Django creates and removes its own disposable test database. A separate non-debug check ran on the same local PostgreSQL/Redis services. Sydney Supabase, Upstash, SMTP, payments, QStash, Vercel, and Production are not targets.

## Remaining limits

- Preview runtime values and protected browser/API workflows remain unverified because SSO blocked the earlier authorized Preview request. No protection bypass was attempted.
- Ruff has existing repository-wide findings; only security-relevant and new-code lint was addressed.
- The prior `pip-audit` scan covered pinned direct requirements with `--no-deps`; it did not resolve or install packages. `pip-audit` was unavailable during this revalidation. `pip check` passed.

No migrations were applied to a hosted database. No schema migration is pending from these code changes.
