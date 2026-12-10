# Configuration reference

Copy [the sanitized example](../.env.example) into a private ``.env`` at the repository root. [Django settings](../config/settings.py) load it without overriding variables already set in the process. Use a secret store in hosted environments. [Compose](../compose.yaml) has separate local-only PostgreSQL credentials.

For boolean settings, ``1``, ``true``, and ``yes`` enable the setting, case insensitive. An empty environment variable overrides a fallback. Leave optional credential groups blank until configured.

## Runtime

| Variable | When needed | Format and local default | Sensitive |
| --- | --- | --- | --- |
| ``DJANGO_DEBUG`` | Local development only | Boolean, defaults false. Set true explicitly in a private local development environment. Missing, empty, or malformed values stay false. | No |
| ``DJANGO_SECRET_KEY`` | Required outside debug | Random string of at least 40 characters in non-debug mode. The built-in fallback and example are for local development only. | Yes |
| ``DJANGO_SECRET_KEY_FALLBACKS`` | Signing-key rotation and recovery | Comma-separated previous secrets retained for signatures and encrypted pending password-recovery recipients. | Yes |
| ``DJANGO_ALLOWED_HOSTS`` | Set outside localhost | Comma-separated hostnames, no schemes. Default ``localhost,127.0.0.1``. | No |
| ``DJANGO_CSRF_TRUSTED_ORIGINS`` | Optional trusted requesting origins | Comma-separated origins with schemes. Default blank. Use HTTPS for hosted origins. | No |
| ``DJANGO_HSTS_SECONDS`` | Non-debug mode | Positive integer seconds, default 3600. Includes subdomains. | No |
| ``DATABASE_URL`` | PostgreSQL for normal operation and integration tests | ``postgresql://`` or ``postgres://`` URI. Remote hosts require ``sslmode=verify-full``. A configured ``sslrootcert`` must be an absolute path to a valid certificate; without one, the system trust store is used. Local loopback and the non-Vercel Compose service name ``postgres`` may use local transport. Default connect timeout 5 seconds. Percent-encode delimiter characters in credentials. | Yes when authenticated |
| ``REDIS_URL`` | Channels, readiness, and non-debug cache | Remote hosts require ``rediss://`` with TLS. Plain ``redis://`` is limited to loopback or the non-Vercel Compose service name ``redis``; Vercel always requires TLS. Channels/readiness use database 0. The non-debug cache falls back to database 1 if unset. An explicit URL applies to both. | Yes when authenticated |
| ``DJANGO_SQLITE_TEST`` | Optional test-only shortcut | Boolean, default false. Uses in-memory SQLite and in-memory Channels. Use in debug mode for quick checks. | No |
| ``QSTASH_MAIL_ENABLED`` | Vercel ``update`` branch Preview dispatch | Boolean. Enabled only when ``VERCEL_ENV=preview``, ``VERCEL_GIT_COMMIT_REF=update``, and this value is true. Default false. | No |
| ``QSTASH_TOKEN`` | Publishing account-mail wake-ups to QStash | Preview-only QStash API bearer token. | Yes |
| ``QSTASH_CURRENT_SIGNING_KEY`` | Verify QStash callbacks | Current QStash request-signing key. Preview only. | Yes |
| ``QSTASH_NEXT_SIGNING_KEY`` | Verify QStash callbacks during key rotation | Next QStash request-signing key. Preview only. | Yes |
| ``QSTASH_ENDPOINT_URL`` | Publish and verify QStash callback destination | Exact HTTPS Preview URL ending ``/internal/qstash/account-mail/``. Must match QStash's destination URL. | No |
| ``QSTASH_URL`` | Optional QStash API endpoint override | HTTPS QStash endpoint. Defaults to ``https://qstash.upstash.io``. | No |
| ``VERCEL_AUTOMATION_BYPASS_SECRET`` | Immediate QStash callbacks to protected Preview deployments | Vercel Deployment Protection Automation bypass token. Configure only in Preview for branch ``update``. Read only there and forwarded through QStash as ``x-vercel-protection-bypass``. If absent, immediate publishing safely skips; the scheduled sweep remains the recovery path. | Yes |
| ``DJANGO_SETTINGS_MODULE`` | Django framework override | Defaults to ``config.settings`` in project entrypoints. | No |
| ``PORT`` | Docker listener override | Integer TCP port, default 8000 in the container command. | No |

### Supabase TLS on Vercel

1. Download the root certificate from the Supabase project's Database Settings.
   [Supabase SSL connection guide](https://supabase.com/docs/guides/database/psql#connecting-with-ssl)
2. Add the full PEM contents, including the certificate delimiters and line breaks, as `SUPABASE_CA_CERT` in the Vercel Preview environment. Ensure Vercel exposes its system environment variables.
   [Vercel system environment variables](https://vercel.com/docs/environment-variables/system-environment-variables#enable-system-environment-variables)
3. Keep the existing Session Pooler URL on port 5432 with `sslmode=verify-full`. When `SUPABASE_CA_CERT` is present in Vercel, Django writes that PEM to a temporary file in the function and passes its absolute path to PostgreSQL, replacing any local or unavailable `sslrootcert` path. TLS hostname and CA verification remain enabled.

### Registration database diagnostics on Vercel Preview

Set `REGISTRATION_DB_DIAGNOSTICS=1` for Preview and enable Vercel system environment variables so Django can read `VERCEL_ENV`. Redeploy the Preview and submit registration once with a staging test account. In the function logs, find the `django.request` error by the response's `X-Request-ID`. A traced database failure includes the operation, the underlying exception class when available, and the PostgreSQL SQLSTATE when supplied by the driver. Remove the Preview setting and redeploy when finished.

### Private staging Compose

| Variable | Value |
| --- | --- |
| `VEYRA_STAGE_IMAGE` | Built staging image reference. Use the reviewed digest when publishing to an approved private registry. |
| `VEYRA_STAGE_ENV_FILE` | Path to the protected staging app environment file. |
| `VEYRA_STAGE_POSTGRES_PASSWORD` | Separate staging database password. Keep the app `DATABASE_URL` consistent with the internal `postgres` service. |
| `VEYRA_STAGE_PORT` | Host loopback listener for the trusted HTTPS proxy. Defaults to 8010. |

The staging manifest injects non-debug mode and `redis://redis:6379/0` for its internal Compose service network. That exact `redis` alias is the documented plaintext exception outside Vercel; use TLS for hosted Redis providers. The development Compose file publishes only IPv4 loopback addresses.

## Identity and email

| Variable | When needed | Format and local default | Sensitive |
| --- | --- | --- | --- |
| ``GOOGLE_CLIENT_ID`` | Google OIDC with both values below | OAuth web-client identifier. Default blank. | Public identifier |
| ``GOOGLE_CLIENT_SECRET`` | Google OIDC | OAuth client secret. Default blank. | Yes |
| ``GOOGLE_REDIRECT_URI`` | Google OIDC | Exact registered callback. Default blank. The example uses ``http://127.0.0.1:8000/auth/google/callback/``. | No |
| ``DEFAULT_FROM_EMAIL`` | Authorized account email sender | Address or display name and address. Default ``Veyra <accounts@veyra.app>``. | No |
| ``RESEND_API_KEY`` | Optional HTTPS mail provider | Default blank. A configured key selects Resend even in debug. | Yes |
| ``EMAIL_HOST`` | SMTP in non-debug mode when Resend is unset | Hostname. Default localhost. | Deployment detail |
| ``EMAIL_PORT`` | SMTP | Integer. Default 1025. | No |
| ``EMAIL_HOST_USER`` | Authenticated SMTP | Username. Default blank. | Yes |
| ``EMAIL_HOST_PASSWORD`` | Authenticated SMTP | Password or token. Default blank. | Yes |
| ``EMAIL_USE_TLS`` | SMTP STARTTLS | Boolean, default false. Mutually exclusive with implicit TLS. | No |
| ``EMAIL_USE_SSL`` | SMTP implicit TLS | Boolean, default false. Mutually exclusive with STARTTLS. | No |

Without Resend, debug mode uses the console backend and non-debug mode uses SMTP. Run the account-mail worker to deliver queued password-recovery messages. Local console mail may contain password-reset and invitation links. Keep that output private.

### QStash mail dispatch on Vercel Preview

See [the staging QStash runbook](QSTASH-STAGING.md). Vercel Preview publishes a signed QStash wake-up after a password-recovery delivery row commits. A five-minute schedule sweeps the same durable queue if publishing fails or a row predates the integration. The signed endpoint processes at most three due recovery messages per request and uses existing database claim and lease logic. It is disabled unless ``VERCEL_ENV=preview`` and ``QSTASH_MAIL_ENABLED=1``.

## Payments and media

| Variable | When needed | Format and local default | Sensitive |
| --- | --- | --- | --- |
| ``PAYMENT_CREDENTIALS_ENCRYPTION_KEY`` | Tenant merchant connection storage | Stable Fernet key. Default blank. Tenant merchant credentials are entered per business and stored encrypted. | Yes |
| ``PAYMENT_CREDENTIALS_ENCRYPTION_FALLBACK_KEYS`` | Payment key rotation and recovery | Comma-separated decryption keys retained while old records or backups need them. | Yes |
| ``VEYRA_BILLING_MIDTRANS_ENV`` | Platform checkout | ``sandbox`` or ``production``. Default sandbox. | No |
| ``VEYRA_BILLING_MIDTRANS_SERVER_KEY`` | Platform checkout and reconciliation | Separate Veyra merchant server key. Default blank. | Yes |
| ``VEYRA_BILLING_MIDTRANS_SIGNATURE_SECRET_KEY`` | Platform Midtrans callback | The Signature Secret Key for Veyra’s subscription merchant and the selected environment. A blank value blocks new checkout and fails closed unless the platform legacy drain is explicitly enabled. | Yes |
| ``VEYRA_BILLING_PUBLIC_ORIGIN`` | Platform checkout | Public origin, no path, HTTPS for hosting. Default blank. | No |
| ``SUPABASE_MEDIA_URL`` | Private archive, with both values below | HTTPS Supabase project origin. Default blank. | Deployment detail |
| ``SUPABASE_MEDIA_BUCKET`` | Private archive | Private bucket name. Default blank. | Deployment detail |
| ``SUPABASE_SERVICE_ROLE_KEY`` | Private archive | Server-only Supabase key. Default blank. | Yes |

Generate a distinct key for each Fernet setting. Copy it directly into the private secret store and retain a protected backup.

```powershell
.\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

New writes use the primary key. Previously written records can use any configured fallback key. Re-encrypt and verify old records before retiring keys, and retain keys separately for any backups still within retention. [Deployment](DEPLOYMENT.md) · [Security](SECURITY.md) · [Payments](PAYMENTS.md)


## Stage 1 payment and worker configuration

| Variable | Purpose | Secret |
| --- | --- | --- |
| VEYRA_TRUSTED_PROXY_IPS | Exact trusted direct proxy peers or dedicated proxy networks used by Uvicorn and login rate limiting. Defaults to loopback. No all-address entries. Include the container loopback health-probe peer. | No |
| VEYRA_WORKER_INSTANCE_ID | Unique per worker replica of the same type. Defaults to the container hostname. | No |
| MIDTRANS_LEGACY_SIGNING_CONNECTIONS | Comma-separated exact IDs for authorized legacy tenant connections. Blank disables fallback. | No |
| VEYRA_BILLING_MIDTRANS_ALLOW_LEGACY_SIGNATURE | Opt in to legacy platform notifications for a drain, separate from tenant compatibility. Default false. | No |
| VEYRA_BILLING_MIDTRANS_APPROVAL_REFERENCE | Independent operator evidence reference for new platform checkout. Use printable ASCII up to 120 characters. | No |
| VEYRA_BILLING_MIDTRANS_APPROVED_AT | Approval time with an RFC 3339 timezone offset. Future approvals are rejected. | No |
| VEYRA_BILLING_MIDTRANS_PREVIOUS_SIGNATURE_SECRET_KEY | Prior platform signing material for an approved cutover. | Yes |
| VEYRA_BILLING_MIDTRANS_ROTATED_AT | Platform cutover time with a timezone offset. | No |
| VEYRA_BILLING_MIDTRANS_PREVIOUS_SIGNATURE_UNTIL | Prior signing key deadline with a timezone offset. Maximum window is 30 days. | No |

Login throttling ignores ``X-Forwarded-For`` unless ``REMOTE_ADDR`` belongs to ``VEYRA_TRUSTED_PROXY_IPS``. Configure ingress to append the actual client address or overwrite client-supplied forwarding headers. Invalid or missing addresses fall back to a shared ``unknown`` counter.
