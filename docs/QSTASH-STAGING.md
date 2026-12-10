# QStash account mail on Preview

Vercel Preview keeps PostgreSQL as the durable source of account-mail work. QStash sends signed wake-up requests; Django reuses the existing delivery rows, SMTP backend, retry state, claim tokens, and two-minute database leases. Redis stays unchanged.

## Preview-only settings

Add these variables to the Vercel **Preview** environment only:

| Name | Purpose |
| --- | --- |
| ``QSTASH_MAIL_ENABLED`` | Set to ``1``. Code also requires Vercel's ``VERCEL_ENV=preview`` and ``VERCEL_GIT_COMMIT_REF=update``. |
| ``QSTASH_TOKEN`` | Publish wake-ups to QStash. |
| ``QSTASH_CURRENT_SIGNING_KEY`` | Verify callbacks signed with QStash's current key. |
| ``QSTASH_NEXT_SIGNING_KEY`` | Verify callbacks during QStash key rotation. |
| ``QSTASH_ENDPOINT_URL`` | Exact HTTPS Preview URL ending ``/internal/qstash/account-mail/``. Use the stable Preview alias and the same URL in QStash. |
| ``QSTASH_URL`` | Optional HTTPS QStash API origin override. Defaults to ``https://qstash.upstash.io``. |
| ``VERCEL_AUTOMATION_BYPASS_SECRET`` | Vercel Deployment Protection Automation bypass token. Set only for Preview; code forwards it only on the ``update`` Preview branch. |

Keep values in Vercel's Preview-only environment. Do not copy them to Production. Use a staging-dedicated QStash account and signing pair if the account also serves Production.

The immediate publisher forwards ``VERCEL_AUTOMATION_BYPASS_SECRET`` as ``Upstash-Forward-x-vercel-protection-bypass``. If it is missing, the publisher logs a sanitized event and skips immediate publication; the five-minute schedule remains the recovery path. Never place the bypass token in ``QSTASH_ENDPOINT_URL`` or logs.

Keep existing Preview ``DATABASE_URL``, Sydney CA configuration, dedicated staging ``REDIS_URL``, and SMTP variables unchanged. Leave ``RESEND_API_KEY`` unset to keep SMTP selected.

## QStash configuration

1. Deploy the reviewed Django revision to Preview with the variables above. The endpoint rejects requests unless the staging flag is enabled. It verifies ``Upstash-Signature`` against the raw body, exact configured destination URL, and current/next signing keys. It accepts only ``POST`` with the fixed account-mail wake-up body.
2. In QStash, create one staging schedule targeting the same exact endpoint URL. Use cron ``*/5 * * * *`` (UTC) and body ``{"task":"account_mail"}``. Set three delivery retries, exponential backoff, and a 45-second request timeout. This sweep recovers old rows and any wake-up that failed to publish.
3. Keep the schedule in the staging QStash account. Do not create a Production schedule.

New verification and recovery rows publish an immediate wake-up after their database transaction commits. The publisher uses three QStash delivery retries, exponential backoff, a 45-second request timeout, and a delivery-specific deduplication ID. If publishing fails, it logs a sanitized event and leaves the durable database row intact for the scheduled sweep.

Each HTTP request handles at most three due rows total, ordered by due time across both queues. QStash gets ``200`` when the batch completes, including when an email attempt is recorded for retry by the existing database logic. Transient endpoint/database failure returns ``503`` so QStash retries. The scheduled sweep handles later SMTP retry times.

QStash delivery is at least once. Database row locks and claim leases prevent two requests from processing the same due row concurrently. SMTP cannot guarantee exactly-once delivery if a provider accepts a message but the process loses the acknowledgement before recording success.

One five-minute schedule uses 288 scheduled deliveries per day, before retries and per-row wake-ups. QStash Free currently allows 1,000 messages per day; monitor total usage and move to usage-based billing if staging exceeds the limit. Each retry is another delivery attempt. [QStash pricing](https://upstash.com/pricing/qstash) · [retry behavior](https://upstash.com/docs/qstash/features/retry) · [signature verification](https://upstash.com/docs/qstash/howto/signature)

## Acceptance checks

- Invalid or missing signature returns ``401``. A signed request with a wrong body returns ``400``. A request to Production with no Preview flag returns ``404``.
- A valid request processes no more than three due rows. Replaying it does not resend rows already claimed or completed.
- Verify both verification and password-recovery rows reach their existing terminal or scheduled-retry states.
- Force a transient database error and confirm ``503`` followed by a successful QStash retry. Force SMTP failure and confirm the row's database retry time advances; the next scheduled sweep retries it.
- Confirm Preview logs contain only safe event names, counts/statuses and exception classes. Do not log recipients, message bodies, tokens, signatures, or credentials.
- Confirm the QStash DLQ and schedule history are visible to staging operators. Review pending verification and recovery rows before first activation because the worker can send both types.
