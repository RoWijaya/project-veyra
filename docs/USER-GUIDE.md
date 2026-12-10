# Veyra user guide

This guide covers supported local application workflows. Exact routes and access rules are in [Features and routes](FEATURES-AND-ROUTES.md) and [Permissions](permissions.md). Use a disposable business for demonstrations.

## Owner setup

1. Register and sign in. New accounts can sign in immediately; email verification and MFA are not features.
2. Create or open a business, set its location and business details, and review the owner workspace.
3. Add categories, products, prices, options, availability, and photos.
4. Invite collaborators and grant only the permissions and locations they need.
5. Configure a payment provider only after its credentials and approval evidence are available. QRIS remains unavailable until the application marks the connection eligible.

## Staff and point of sale

1. Sign in as an invited staff user. Open only the Management areas allowed by assigned permissions.
2. In POS, choose the location and add available products. Review the server-calculated total.
3. Record cash, or record terminal-card acceptance after the merchant's external terminal succeeds.
4. Use the order queue to track kitchen/bar progress. Completing a counter order requires recorded payment.
5. Open the receipt or history to review a sale. Physical printing needs a compatible station agent and printer.

## Guest ordering

1. Open a current signed table link or location ordering link.
2. Choose available products and options, edit quantities, and review the cart.
3. Submit the order. Use only the payment choices presented by the server.
4. Track the order using its private guest page. Do not share the link.

Live QRIS provider settlement is not established by a local demonstration. Use a clearly labeled mock or approved sandbox only.

## Inventory, purchasing and reports

Use Management to record stock counts and adjustments, manage recipes and suppliers, submit purchase orders, and receive deliveries in stages. Review sales and voucher reports with their business and location filters. General inter-location stock transfers, accounting exports, and several advanced reports are not implemented.

## Recovery and operations

Use password recovery if sign-in fails. Operators should check worker health and delayed queues using the commands in [Operations](OPERATIONS.md). Do not use test accounts or customer data for a public demonstration.

