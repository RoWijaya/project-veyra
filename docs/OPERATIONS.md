# Operations

[Deployment](DEPLOYMENT.md) covers release topology, configuration and backup/restore. [Development](DEVELOPMENT.md) covers local startup.

## Workers and health

| Command | Responsibility | Default interval |
| --- | --- | --- |
| ``python manage.py process_outbox`` | Publish due operational events to Channels, check pricing and banner schedule boundaries, and deliver private media archive work. | Two seconds when idle. |
| ``python manage.py process_account_mail`` | Deliver queued password recovery messages, retry temporary failures and retain terminal delivery state. | Two seconds while idle, with bounded backoff per delivery. |
| ``python manage.py process_billing`` | Advance subscription boundaries, manage renewals and reconcile pending platform attempts. | 60 seconds. |
| ``python manage.py process_refunds`` | Check pending Midtrans refunds using provider status. It does not submit new refunds. | 60 seconds, with per-refund retry timing. |
| ``python manage.py check_realtime`` | Send and receive an actual Channels group message. Run against the target Redis connection. | On demand. |

All four workers accept ``--once`` for a single cycle and ``--interval`` for polling frequency. Long-running workers record progress with a 180-second Redis heartbeat and stop between bounded jobs on shutdown. The staging supervisor restarts a crashed process. Use `python manage.py check_worker <name>` and `python manage.py check_operational_queues` for heartbeats, delayed work and terminal mail/print failures. Alert on failures and review pending event ages before resuming service. Outbox retries keep authoritative events in PostgreSQL. Printing uses external paired devices, with app-level queue and acknowledgement status.

``GET /healthz/`` reports liveness. ``GET /readyz/`` runs a PostgreSQL query and Redis PING. It returns 503 with a generic unavailable status if either dependency fails. It does not verify workers, migration level, email, or payment-provider connectivity.

For a database-only Preview check, ``GET /internal/preview/database-ready/`` is enabled only on the protected ``update`` Preview while ``REGISTRATION_DB_DIAGNOSTICS`` is enabled. It also requires the configured Vercel protection-bypass header. It runs only ``SELECT 1``, closes the database connection, and returns a generic status plus an allowlisted error category. It does not check migration state. Use ``vercel curl /internal/preview/database-ready/ --deployment <preview-deployment>`` from an authorized Vercel CLI session; never put the bypass token in a URL or log.

## Logging and triage

- `core.observability.SafeJSONFormatter` emits allowlisted structured JSON to process stdout. Request logs include request ID, route pattern, method, status and duration; exception text and tracebacks are intentionally omitted. Vercel or the selected host controls external log persistence, search, retention and alerts. Veyra has no administrator-facing error-log viewer.
- Application errors and operational events are not the same as security audit events. `AuditEvent` records selected application actions. PostgreSQL `DatabaseAuditEvent` triggers record allowlisted row changes for selected tables; they do not capture statements that fail and roll back. Business reports aggregate sales data and are not error reports.
- Use the response's ``X-Request-ID``, timestamp and route pattern to locate ``request.completed``. Allowlisted app events carry method, route pattern, duration and status without raw paths, request bodies, tokens, or arbitrary exception text. Keep reverse proxy access logs and debug console mail private.
- Check dependency readiness, then worker supervision. Check unpublished outbox count, oldest creation time, attempts and next retry. Confirm the current resource in an authorized browser after reconnect.
- For access issues, confirm owner or membership, active state, permission, applicable location and entitlements. Revoke a lost device in Management. Password recovery uses expiring reset tokens and preserves normal sign-in protections.
- Use sanitized internal IDs when coordinating a payment incident. Compare verified provider transactions with scoped Veyra records. Leave ambiguous attempts unresolved until authoritative evidence arrives.

Worker heartbeats and aggregate queue diagnostics are available in the staging image. Hosted acceptance still needs a protected log collector, an alert destination and tested escalation. Classify repeated SMTP or Resend errors before reviewing or requeuing affected password recovery jobs. The worker records provider acceptance without asserting inbox delivery. Password reset requests are throttled and use expiring single-use tokens. SMTP acknowledgement loss can still produce duplicate messages.

## Investigate an unconfirmed QRIS attempt

1. Find the order and merchant reference in the tenant payment records. For Midtrans, use the existing payment retry to request current provider status.
2. Treat an unresolved attempt as a hold on collection. Wait for authenticated terminal evidence before generating another QR or collecting cash or card. BCA currently depends on callbacks for this resolution.
3. If the payment shows Reconciliation required, compare the amount, merchant reference and provider transaction ID with the merchant portal. Escalate contradictory captures through the approved provider procedure and preserve the audit history.

## Investigate an unconfirmed refund

1. Check the original capture and refund reference in the approved provider dashboard and in Veyra's refund history.
2. Use the verification action or let the refund worker recheck status. A pending result retains the reservation.
3. Only retry through the supported owner action. It reuses the existing merchant refund key within the supported retry window.
4. Resolve balance and receipt differences after confirmed evidence. Operational order cancellation is a separate action.

[Payment and refund lifecycle](PAYMENTS.md) · [Security and recovery](SECURITY.md)

[UAS technical compliance guide](uas/README.md) · [Database audit design](DATABASE.md#postgresql-trigger-based-change-audit)


## Replica progress and queue incident response

Worker progress is scoped to the container hostname by default. Set a unique VEYRA_WORKER_INSTANCE_ID for each worker process sharing a host and worker type. Each process launch writes a new generation value. Use the container-local check, or pass the expected identity with check_worker WORKER --instance ID. A healthy idle worker renews its progress key. An absent key means the expected replica is stalled, stopped or unable to reach Redis. A working peer cannot satisfy another replica's check.

Outbox dispatch permits 12 claims with bounded backoff. An exhausted or abandoned final lease stays in PostgreSQL with a failure timestamp. Exhausted events stay visible to check_operational_queues. Investigate the event and dependency under restricted access, fix the cause and record the incident before running python manage.py redrive_outbox --business SLUG --event UUID --evidence INCIDENT. Redrive reuses the event identity and keeps an audit record. Inventory views obtain the current scoped balance, so an old notification cannot overwrite newer stock.

Set separate alarms for the public health endpoint, database connectivity, Redis connectivity, each expected worker replica and delayed or exhausted queue work. Keep the alert route private. Use a protected database probe with pg_isready plus an authenticated read and a protected redis-cli PING with approved credentials. A green web dependency probe does not vouch for worker progress. A crash is supervised by the container restart policy. Test operator or host-level action for a stalled process. Verify an alert is delivered and acknowledged for each class before marking hosted monitoring accepted. Customer emails, password-reset links, raw payment events and credentials do not belong in alerts.

Password recovery uses the supervised account-mail worker. The public response is independent of account membership. Operators can inspect aggregate delayed and failed counters. A terminal request clears its queued recipient data. Encourage a fresh request after fixing delivery. Use a dedicated staging recipient to confirm sender acceptance and inbox arrival. Keep the debug console mail backend confined to synthetic local fixtures.
