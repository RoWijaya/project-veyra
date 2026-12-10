# Veyra project overview

**Product:** Veyra, multi-tenant point-of-sale and restaurant operations SaaS  
**Positioning:** Everything in sync.

Veyra helps cafés, restaurants, bakeries, and other merchants manage guest ordering, sales, preparation, stock, staff access, and reporting in one business-scoped application. A business can have multiple locations, staff memberships, and its own catalog and payment connections.

## Users and workflows

- Guests browse signed table or location ordering pages, build carts, submit orders, and track eligible order state.
- Owners manage businesses, locations, staff permissions, catalog, pricing, inventory, payments, and reports.
- Staff use permission-scoped Management and POS workflows.
- Kitchen, bar, and paired stations receive scoped operational work through HTTP APIs and real-time updates.

## Core capabilities

Account/password recovery, tenant membership and permission checks, catalog and promotions, signed guest ordering, POS, KDS/bar, inventory and purchasing, cash and terminal-card recording, gated QRIS integrations, subscription billing, receipts, and PostgreSQL-backed outbox delivery.

Some providers and hardware remain unverified. See [feature status](FEATURE-STATUS.md) for exact boundaries.

## Architecture and technology

Django 6.1.3 serves server-rendered pages and JSON APIs. Uvicorn runs the ASGI app; Django Channels provides authenticated WebSockets. PostgreSQL is the source of truth. Redis supports Channels, cache, and rate limits. Workers process operational outbox, account mail, billing, and refunds. Optional integrations include Google OIDC, Gmail SMTP/Resend, QStash, Supabase Storage, Midtrans, and BCA SNAP QRIS.

See [architecture](ARCHITECTURE.md), [database](DATABASE.md), and [integration reference](INTEGRATION-REFERENCE.md). Start with [README](../README.md) for local setup.

