# Data model and integrity

[core/models.py](../core/models.py) defines the application schema. PostgreSQL is authoritative. Redis carries transient events and cache data. The relationships below were checked against Django model metadata. Nullable references and secondary foreign keys are described in the tables.

## Tenancy, workspace and storefront

```mermaid
erDiagram
    USER ||--o{ MEMBERSHIP : joins
    USER o|--o{ BUSINESS : owns
    BUSINESS ||--o{ MEMBERSHIP : admits
    BUSINESS ||--o{ LOCATION : contains
    BUSINESS ||--o{ DEPARTMENT : contains
    BUSINESS ||--o{ WORKSPACE : contains
    DEPARTMENT o|--o{ WORKSPACE : groups
    LOCATION o|--o{ WORKSPACE : hosts
    WORKSPACE ||--o{ WORKSPACE_ASSIGNMENT : has
    MEMBERSHIP ||--o{ WORKSPACE_ASSIGNMENT : holds
    BUSINESS ||--o{ STATION : configures
    LOCATION o|--o{ STATION : scopes
    STATION ||--o{ PAIRED_DEVICE : pairs
    BUSINESS ||--o| ORDERING_PAGE : configures
    ORDERING_PAGE ||--o{ ORDERING_PAGE_SNAPSHOT : versions
```

| Entities | Relationships and constraints |
| --- | --- |
| User, GoogleIdentity | Email is the primary account identifier. Google binds a unique provider subject. The retired authenticator table is removed by unapplied migration 0044. |
| Business, Membership, Invitation | Business has a nullable canonical owner to preserve legacy rows after migration. Membership is unique per user and business. Its explicit permission list and inventory-location grant are independent of Django admin groups. Invitations belong to a business and record the inviting user. |
| Location and DiningTable | A location belongs to a business. A table has a business and location, a unique name within that business and location, and independently revocable ordering-link state. |
| Department, Workspace, WorkspaceAssignment | All derive their tenant from the business or linked membership and workspace. Assignment pairs are unique. These schema relationships are historical configuration, not active grants. |
| Station, Printer, StationPairingCode, PairedDevice | A station has a business and optional location and printer. Pairing and device credentials link to the station. Capabilities and active state are enforced by the API. |
| OrderingPage and OrderingPageSnapshot | Business has at most one ordering page. A page has at most one unnumbered draft and one history snapshot per publication number. Publish locks and updates the live page and history together. |

## Commerce and inventory

```mermaid
erDiagram
    BUSINESS ||--o{ PRODUCT : sells
    CATEGORY o|--o{ PRODUCT : groups
    PRODUCT }o--o{ MODIFIER_GROUP : offers
    MODIFIER_GROUP ||--o{ MODIFIER_OPTION : contains
    BUSINESS ||--o{ ORDER : takes
    ORDER ||--o{ ORDER_LINE : has
    PRODUCT ||--o{ ORDER_LINE : references
    ORDER ||--o| ORDER_TENDER : records
    ORDER ||--o{ PAYMENT_TRANSACTION : attempts
    PAYMENT_CONNECTION ||--o{ PAYMENT_TRANSACTION : authorizes
    ORDER ||--o{ ORDER_REFUND : records
    VOUCHER ||--o{ VOUCHER_REDEMPTION : applied
    ORDER ||--o| VOUCHER_REDEMPTION : has
    SUPPLIER ||--o{ PURCHASE_ORDER : supplies
    PURCHASE_ORDER ||--o{ PURCHASE_ORDER_LINE : has
    PURCHASE_ORDER ||--o{ PURCHASE_RECEIPT : receives
    PURCHASE_RECEIPT ||--o{ PURCHASE_RECEIPT_LINE : contains
    PURCHASE_ORDER_LINE ||--o{ PURCHASE_RECEIPT_LINE : fulfills
    INVENTORY_ITEM ||--o{ INVENTORY_BALANCE : holds
    LOCATION ||--o{ INVENTORY_BALANCE : locates
    INVENTORY_BALANCE ||--o{ STOCK_COUNT : reconciles
    PURCHASE_ORDER_LINE ||--o{ SUPPLIER_RETURN : returns
```

| Entities | Relationships and constraints |
| --- | --- |
| Category, Product, ProductImage | Tenant-scoped catalog. Category and station references on Product are optional. ProductImage stores normalized bytes linked to its product. |
| ModifierGroup, ModifierOption, Promotion, Voucher | Groups link to products and locations, and each option belongs to a group. Promotions and vouchers have optional product/category/location targets. Voucher codes are normalized and unique per business. Usage is committed with order creation under locks. |
| GuestCart, Customer and Order | A cart has exactly one table or pickup location scope, is unique per session and scope, and may link to its checked-out order. Customer belongs to a business. An order can reference a location, table, customer, creating user or paired device. |
| OrderLine and OrderLinePromotion | A line references a product and freezes name, category, price, quantities, modifier choices and discount data at checkout. Promotion details are saved separately against the line. Reports and receipts can use captured values after edits to the catalog. |
| PaymentConnection, PaymentTransaction, OrderTender and OrderRefund | Tenant provider connection is unique by business and provider. Payment attempts link to an order and its connection. Tender records staff-confirmed money. Refund records bind to exactly one eligible capture source and keep positive amounts and independent status. Order and payment idempotency are constrained. Refund requests reserve the refundable amount and never rewrite the original capture. |
| Supplier, PurchaseOrder, PurchaseOrderLine, PurchaseReceipt, PurchaseReceiptLine | Business owns supplier and order. Purchase orders reference location, supplier and creator. A receipt references the order and actor. A receipt line links to the original purchase line. Constraints guard duplicate references, receipt replays and invalid amounts. |
| InventoryItem, InventoryBalance, RecipeLine, StockMovement | Balance is unique per item and location and cannot go negative. Recipes reference product and ingredient. Stock movements record tenant, item, location and optional cause, including order and receipt line. Transactional locks protect state changes and the append-only ledger explains deltas. |
| StockCount and SupplierReturn | A count links to a balance and optionally a ledger movement when the quantity changes. A return links to the received purchase line and its reversing stock movement. Returns cannot exceed the received balance or consume unavailable stock. |

## Billing and operational data

BusinessSubscription has one business, current plan, and optional pending plan. BillingInvoice retains subscription and plan references and the agreed price and period. BillingAttempt records provider attempts under an invoice. Constraints prevent multiple open invoices or pending attempts in the protected scope. SubscriptionEvent retains append-only plan/access changes with an optional actor. Tenant payment tables are separate from these billing tables.

AuditEvent preserves important actions. PaymentWebhookEvent records replay and processing evidence. PrintJob holds a durable job linked to an order and optional printer or station. OutboxEvent holds pending delivery work. Application-level append-only protections do not replace database-role restrictions or backups.

## Focused UML class diagram

The diagram shows core tenant, commerce, payment, and inventory relationships. It omits unrelated fields and secondary relations; all edges correspond to Django model fields.

```mermaid
classDiagram
    class User
    class Business
    class Membership {
      permissions JSON
      active bool
      inventory_restricted bool
    }
    class Location
    class Category
    class Product
    class Order
    class OrderLine
    class OrderTender
    class PaymentConnection
    class PaymentTransaction
    class OrderRefund
    class InventoryItem
    class InventoryBalance
    class StockMovement
    class OutboxEvent
    class AuditEvent
    class DatabaseAuditEvent {
      table_name string
      operation string
      record_id string
      occurred_at datetime
      business_id UUID
      row_actor_id bigint
      database_role string
      transaction_id bigint
      old_values JSON
      new_values JSON
    }

    User "1" --> "0..*" Membership
    Business "1" --> "0..*" Membership
    User "0..1" --> "0..*" Business : owner
    Membership "0..*" --> "0..*" Location : inventory_locations
    Business "1" --> "0..*" Location
    Business "1" --> "0..*" Category
    Business "1" --> "0..*" Product
    Category "0..1" --> "0..*" Product
    Business "1" --> "0..*" Order
    Order "1" --> "0..*" OrderLine
    Product "1" --> "0..*" OrderLine
    Order "1" --> "0..1" OrderTender
    Order "1" --> "0..*" PaymentTransaction
    PaymentConnection "1" --> "0..*" PaymentTransaction
    Order "1" --> "0..*" OrderRefund
    InventoryItem "1" --> "0..*" InventoryBalance
    Location "1" --> "0..*" InventoryBalance
    InventoryItem "1" --> "0..*" StockMovement
    Business "1" --> "0..*" OutboxEvent
    Business "0..1" --> "0..*" AuditEvent
    User "0..1" --> "0..*" AuditEvent : actor
```

`DatabaseAuditEvent` deliberately stores tenant and actor identifiers as values, not foreign keys. This preserves evidence if a business or user row is later removed. The audit model has no application route or Django admin registration. Row-level security denies reads for ordinary database roles; superusers and `BYPASSRLS` roles bypass it.

## PostgreSQL trigger-based change audit

Migration [`0045_postgresql_database_audit`](../core/migrations/0045_postgresql_database_audit.py) creates `core_databaseauditevent`, three query indexes, PostgreSQL trigger functions, and row triggers for `Business`, `Membership`, `Location`, `Category`, `Product`, `Order`, `OrderTender`, `PaymentConnection`, `PaymentTransaction`, `OrderRefund`, `InventoryItem`, `InventoryBalance`, `StockMovement`, and `PurchaseOrder`.

For each committed INSERT, UPDATE, or DELETE, a trigger records table, operation, record ID, database role, transaction ID, timestamp, and tenant ID where available. `row_actor_id` is populated on INSERT only when the source row has an explicit `actor_id` or `recorded_by_id`; it describes that row's actor, not necessarily the person who later updates it. The application does not currently propagate request actors into PostgreSQL session context, so UPDATE/DELETE actor IDs remain null. `old_values` and `new_values` use a strict allowlist of operational identifiers/status/timestamps. The allowlist excludes names, email, addresses, notes, credentials, tokens, payment references, amounts, prices, and other unapproved fields. It is a partial snapshot by design, not a copy of the full row.

The audit table is not attached to the row-change trigger. An insert guard rejects direct audit-row creation; update and delete guards protect rows. Forced row-level security and no SELECT policy deny reads to ordinary database roles. PostgreSQL superusers and roles with `BYPASSRLS` bypass row security; the effective hosted role must be checked before claiming stronger isolation. There is no tenant-facing route or Django admin registration. Privileged database operators can inspect the log through an authorized database connection. The table owner can truncate or alter its own audit infrastructure, so this is not tamper-proof storage.

These triggers record row changes inside the same transaction. If that transaction rolls back, the audit row rolls back too. They do **not** capture every failed SQL statement or survive transaction rollback. Use PostgreSQL server error logging and an approved external log sink for failed-query diagnostics; do not describe row triggers as a database error-reporting service.

Use [migration files](../core/migrations/) for exact history. Migration `0045_postgresql_database_audit` was tested on disposable local PostgreSQL. Migration `0046_user_email_case_insensitive_unique` adds case-insensitive email uniqueness after checking for existing conflicts; its account regression tests currently use isolated SQLite. Neither migration has been applied to hosted databases. [Development](DEVELOPMENT.md#routine-checks) · [Backup and restore](DEPLOYMENT.md#backup-and-restore)
