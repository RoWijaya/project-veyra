# Security architecture

This page describes implemented protections and remaining assurance work. [Access model](permissions.md) · [ASVS verification register](ASVS-VERIFICATION.md)

## Identity and sessions

- Account registration creates an active account with its password in one transaction. No email-verification gate or verification delivery is required. Password recovery uses Django tokens and a separate durable delivery queue. Invitation access uses a hashed, expiring token bound to the business and intended identity.
- The Google flow uses Authlib for OIDC, discovery, state, nonce, S256 PKCE, and signed token validation. Google’s signed `email_verified` claim and unique provider subject are required to trust the external identity; Veyra does not run a separate email-verification workflow. An existing local account requires explicit linking after sign-in. Provider tokens are not persisted.
- MFA was permanently removed application-wide. Password and Google OIDC sign-in remain. Account access still checks active status, session integrity, rate limits, permissions and tenant boundaries.
- Django sessions are HttpOnly and SameSite Lax. Production enables Secure session and CSRF cookies, HTTPS redirection and positive HSTS. The session is browser-close scoped with a configured 12-hour age. Protected streams recheck current permissions and the active Django session before sending affected data. Session inventory and Google unlinking remain absent.

[Identity implementation](../core/identity.py) · [MFA retirement decision](decisions/0004-mfa-retirement.md)

## Tenant, guest and device access

The business slug is only a selector. The server resolves ownership or an active membership and checks its explicit permissions, subscription entitlements, and applicable location grants. Submitted IDs are looked up within that scope. The owner's Team location grant applies across location, stock, purchase, order, tender, receipt, table, station, report and builder-preview workflows. A restricted member sees only enumerated locations. Unlocated legacy records and unassigned stations are business-wide. Tenant-wide campaign, modifier and voucher editors require unrestricted location scope. Owners manage merchant configuration, publication and billing. Department and workspace assignments are context. Owners can disable memberships and pending invitations while retaining audit history.

Guests receive revocable signed table or pickup links. Each placed order relies on a separate signed HttpOnly tracking cookie. The order UUID does not grant access by itself. Guest tracking checks the signed order cookie at connection and before each snapshot. Admin and guest streams check current authorization every 30 seconds while idle and close with 4403 when access expires. Authenticated streams check the active Django session on delivery. Order event delivery resolves the current authorized order and location in PostgreSQL. Station pairing uses a short-lived single-use code. Subsequent API requests check the SHA-256 digest of the presented bearer token and the station's current capabilities, location, and revocation state. Browser session and paired-device authorization are separate. [Permission reference](permissions.md) · [Real-time authorization](REALTIME.md)

| Surface | Authorization boundary |
| --- | --- |
| Management orders, tenders, receipts and reports | Active membership and relevant action permission intersect with the owner's allowed locations. Views scope lists and details. Mutation services resolve the membership again before locking the order or stock record. |
| Locations, tables and stations | A table mutation checks the existing location and any destination. Pickup toggles check the active authorized location. Station screens scope the station and order. A restricted member cannot create business-wide locations or employee invitations. |
| Procurement and inventory | Supplier purchasing and stock records are location-filtered on read and mutation. Shared tenant catalog and supplier metadata retain their existing separate permissions. Location-targeted campaign configuration needs business-wide scope. |
| Browser WebSockets | Routes derive channel groups from the authenticated tenant or verified guest capability. Incoming messages cannot add subscriptions. Order events use a fresh authorized snapshot. Inventory and purchase events check location before forwarding. |
| Device and provider endpoints | Paired devices use current station, capability, token and location checks. Merchant callbacks derive the tenant from the original payment attempt, require signature verification and preserve authoritative provider reconciliation. |
| Owner and platform operations | Owners control credentials, published settings, refunds, station provisioning, subscription billing and offboarding. Django admin uses shared password authentication and permissions. |

## HTTP and data handling

| Risk | Implemented control |
| --- | --- |
| CSRF | Django's middleware and template tokens protect browser write forms. Provider callbacks and the bearer-token device API use distinct server-side authentication. |
| XSS and framing | Django templates autoescape by default. The CSP uses same-origin sources with a jsDelivr script exception for the landing dependency. The builder accepts constrained presentation values, uses a scoped style nonce in storefront responses, and allows private same-origin framing with form submission blocked in preview. Other pages restrict framing. Camera, microphone, and geolocation are disabled by the policy. |
| SQL injection and wrong IDs | ORM queries and bound parameters are used. Django forms and service validation check ranges, enums, and relationships. Custom SQL, including readiness queries, needs the same review standards when changed. |
| Uploads | Pillow decodes allowed still images, rejects invalid, animated, or oversized files, and writes WebP bytes. Business, preview and guest routes check access before serving bytes. The optional Supabase bucket is private and the server keeps its service-role key. |
| Replay and concurrent writes | Unique keys, row locks, and state checks protect selected order, tender, voucher, payment, stock, purchase, refund, and publication workflows. The financial and stock ledgers preserve earlier records. |
| Logging | Structured events include sanitized route patterns and request identifiers. Request bodies, cookie values, signed paths, credentials, and arbitrary exception text are excluded from the normal application log. Proxy access logs and console email need separate configuration. |

## Payment and recovery boundaries

Only the tenant owner manages encrypted merchant credentials. Platform checkout uses its own merchant. The two Midtrans routes verify separate signing credentials before status reconciliation. Tenant callback lookup binds the order, connection, provider, environment and business. A distinct signing key disables legacy Server Key verification for that connection. Adapter and callback code checks provider signatures, status and identity before accepting payment evidence. The outbound QRIS charge follows a committed attempt reservation. Tender and callback settlement use the same order lock. Replays use request digests and state guards, and unexpected late captures enter reconciliation. Cash recording and terminal-card confirmation are staff actions. Important changes generate audit events. [Payment lifecycle](PAYMENTS.md)

Back up PostgreSQL and the separate encryption and application signing keys through protected channels. Recovery uses an isolated target first and verifies tenant boundaries, stock, payment and media integrity. Redis data is transient. An optional private media archive can be rebuilt from PostgreSQL. [Recovery procedure](DEPLOYMENT.md#backup-and-restore)

## Open assurance

The test suite covers scoped HTTP routes, password and Google authentication, signed guest and device access, CSRF, uploads, and payment invariants in local or simulated environments. The ASVS register has no formal acceptance. Hosted review still needs a trusted TLS proxy and log collector, secrets and recovery controls, live provider callback verification, abuse-control and capacity testing, and independent security review. [Test evidence](TESTING.md) · [Incident procedures](OPERATIONS.md)

## Database change audit

Migration `0045_postgresql_database_audit` adds PostgreSQL trigger records for selected business, membership, catalog, order, payment, inventory, and purchasing tables. Trigger snapshots use a strict operational-field allowlist; they do not store names, contact details, credentials, tokens, payment references, prices, or amounts. Tenant IDs are stored as values, not foreign keys, so records survive deletion. Forced row-level security and no SELECT policy deny reads to ordinary database roles. Superusers and `BYPASSRLS` roles bypass that control, so the effective hosted role still needs review. There is no application or Django-admin audit viewer.

This is row-change auditing, not failed-query logging. Trigger inserts share the source transaction and disappear if it rolls back. Database administrators who need failed SQL diagnostics must use PostgreSQL server logs and a protected external log sink. The trigger migration and behavior were verified only on disposable local PostgreSQL; hosted databases were not accessed or migrated.

[Trigger design and exact table list](DATABASE.md#postgresql-trigger-based-change-audit) · [Dated test evidence](TESTING.md#uas-database-audit-implementation)
