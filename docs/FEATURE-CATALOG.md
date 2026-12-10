# Veyra feature catalog

This catalog summarizes current capability. **PASS** means local automated or browser evidence covers the described workflow; it does not mean hosted-provider acceptance. Detailed implementation and test links live in [FEATURE-STATUS](FEATURE-STATUS.md) and [FEATURE-IMPLEMENTATION-REGISTER](FEATURE-IMPLEMENTATION-REGISTER.md).

| Area | Status | Boundary |
| --- | --- | --- |
| Registration, password login, logout, password recovery | PASS | Local regression coverage. No email verification or MFA. Live sender delivery is separate. |
| Google OIDC and account linking | UNVERIFIED | Simulated identity tests pass; live Google consent and callback configuration remain unverified. |
| Businesses, memberships, roles, permission-scoped access | PASS | Local authorization and tenant isolation tests cover named workflows. |
| Catalog, modifiers, schedules, vouchers and ordering builder | PASS | Local tests and dated browser evidence. Full screen-reader acceptance is open. |
| Signed guest QR ordering and private tracking | PASS | Local application/browser evidence; live payment acceptance is separate. |
| POS, receipts, kitchen and bar | PASS | Local workflows; physical printer transfer needs a compatible station and hardware. |
| Inventory, counts, purchasing and supplier returns | PASS | Local transactional and concurrency tests; general transfers and accounting integration are absent. |
| Tenant Midtrans QRIS and refunds | PARTIAL | Simulated provider paths; merchant approval, live callback, settlement and refund acceptance are open. |
| BCA SNAP QRIS | PARTIAL | Existing status/callback adapter; new initiation remains gated pending provider contract approval. |
| Platform subscription billing | PARTIAL | Local and simulated workflows; live platform merchant, callback and settlement are unverified. |
| Reports | PARTIAL | Sales, product, payment and voucher reporting exist; export and richer accounting/operations reports are absent. |
| Channels/WebSockets and outbox | PASS | Local PostgreSQL/Redis coverage; hosted WSS and operational alerting are unverified. |
| SMTP/Resend, QStash, Supabase media archive | UNVERIFIED | Local/mocked behavior exists; hosted sender, queue, storage permissions and delivery require acceptance. |
| Customer CRM, loyalty and general notifications | NOT IMPLEMENTED | Customer records exist; accounts, segmentation, points, preferences, and inbox are not supported. |

See [Testing](TESTING.md), [Payments](PAYMENTS.md), [Real-time delivery](REALTIME.md), and [Deployment gates](DEPLOYMENT.md) for evidence and limits.

