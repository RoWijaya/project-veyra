# Integration reference

Configuration names and formats are maintained in [Environment](ENVIRONMENT.md). This table distinguishes implementation from external acceptance.

| Integration | Application use | Current acceptance |
| --- | --- | --- |
| PostgreSQL / Supabase | Authoritative application data and transactions. Remote connections require verified TLS and a trusted CA. | Local PostgreSQL verified; hosted acceptance must use the target environment and approved credentials. |
| Redis / Upstash | Channels, shared cache and rate limiting. Remote Redis requires TLS. | Local Redis verified; hosted endpoint and alerting remain external checks. |
| Django Channels | Authenticated, permission- and tenant-scoped operational WebSockets. | Local groups/reconnect and authorization tests; hosted WSS remains unverified. |
| QStash | Preview-only wake-up for durable password-recovery mail processing. The database queue and bounded batch remain authoritative. | Signature, dedupe and retry behavior tested locally; deployed Preview credentials and callbacks need verification. |
| SMTP / Resend | Password recovery and invitation messages. | Local and mocked tests; hosted sender approval, inbox delivery and monitoring remain unverified. |
| Google OIDC | Sign-in and explicit account linking. | Signed simulated responses tested; live consent and exact callback remain unverified. |
| Midtrans tenant QRIS | Guest/station payment attempts, verified status, callbacks and supported refunds. | Simulated transport; approved merchant, live callbacks and settlement remain unverified. |
| BCA SNAP | Existing QRIS status and callback compatibility. | New initiation is gated pending provider-approved contract and acceptance. |
| Midtrans platform billing | Separate merchant for Veyra subscription invoices. | Local/simulated coverage; live merchant and callback remain unverified. |
| Supabase Storage | Optional private archive of normalized media. PostgreSQL remains the application serving source. | Mocked adapter tests; bucket policy and hosted copy/recovery unverified. |
| Printer/station hardware | Durable jobs, acknowledgements and controlled reprints. | Browser receipt layouts tested; actual printer output and compatible agent remain unverified. |

Never use tenant payment credentials for platform billing. Never infer provider funds from a browser redirect or unsigned request. See [Payments](PAYMENTS.md), [QStash staging](QSTASH-STAGING.md), and [Operations](OPERATIONS.md).

## Provider contract notes

Midtrans' current [access-key guidance](https://docs.midtrans.com/docs/access-keys) uses a distinct Signature Secret Key for notification signatures. The current adapter reads that separate key; its legacy Server Key path requires an explicit per-connection drain allowlist. Verify key rotation and old-notification handling with the approved merchant before enabling live traffic.

BCA's [SNAP service guidance](https://www.bca.co.id/en/Campaign/2023/Migrasi-SNAP) identifies QRIS MPM generation, transaction status, and notification services and requires applicable onboarding/verification. Veyra keeps new BCA initiation gated until the merchant contract and exact callback/status behavior are accepted.

