# Veyra video demonstration script

Use a disposable local or approved staging environment with synthetic data. Start workers before the recording. Never show secrets, private customer data, a real payment, or a Production dashboard. If a scene's required provider or hardware is unavailable, show the application state and name the blocker; do not simulate success without a visible mock label.

| Scene | Show and action | Expected result / narration | Setup and availability |
| --- | --- | --- | --- |
| 1. Introduction | Show landing and product name. | Explain Veyra connects ordering and merchant operations. | Local demo environment. |
| 2. Registration and login | Register synthetic user, then sign in. | Account is immediately usable; email verification and MFA are not features. | Disposable email identity. |
| 3. Business dashboard | Open a seeded business and location. | Explain tenant scope and owner access. | Seeded business. |
| 4. Menu and products | Add or edit a category/product and availability. | Guest menu reflects saved catalog. | Synthetic catalog and image. |
| 5. QR ordering | Open signed table or pickup link, add item/options. | Cart uses server prices and valid availability. | Current signed link. |
| 6. Checkout | Submit a counter-pay order. | Order is created and private tracking is available. | Do not claim provider payment. |
| 7. Payment | Show payment eligibility or mock callback test. | Explain provider approval gates and trusted confirmation. | Clearly labeled mock; sandbox only if approved. No real payment. |
| 8. POS | Open queue, accept cash test tender. | Order and receipt state update. | Disposable test order; no cash exchange. |
| 9. Kitchen display | Advance an order through preparation. | Authorized station sees status changes. | Seeded station/location. |
| 10. Bar operations | Show routed beverage work. | Bar receives only relevant scoped items. | Seeded beverage item. |
| 11. Real-time updates | Keep guest and staff contexts open, change state. | Guest page updates without refresh. | Local ASGI, Redis and outbox worker. |
| 12. Inventory | Receive a small synthetic purchase or record a count. | Stock movement is recorded transactionally. | Disposable fixture. |
| 13. Staff permissions | Compare owner and restricted staff pages. | Restricted account cannot use ungranted actions. | Two isolated synthetic accounts. |
| 14. Reports | Filter sales by period/location. | Show available totals and explain report limits. | Seeded synthetic orders. |
| 15. Business settings | Show business/location and payment configuration state. | Explain provider credentials are kept outside source. | Do not open or reveal secret fields. |
| 16. Tenant isolation | Open two separate businesses and compare data. | Each context sees only its own resources. | Two synthetic businesses and contexts. |
| 17. Security and reliability | Show health checks, queue/worker status, and test evidence. | Explain TLS, scoped permissions, idempotency and remaining external gates. | Use sanitized output only. |

## Recording checklist

- Confirm the app, database, Redis and needed local workers are healthy.
- Use separate browser profiles for guest, owner and restricted staff.
- Hide browser password managers, email addresses, tokens and environment panels.
- Use a mock or approved sandbox payment. Do not submit a real payment.
- End with the actual test totals and remaining deployment gates from the current test report.

