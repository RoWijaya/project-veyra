# 0004: Permanently retire multi-factor authentication

Status: accepted. Date: 2026-12-10.

## Decision

Remove authenticator setup, TOTP and recovery-code checks, MFA challenges, enforcement, routes, UI, dependencies, and account-factor session state from the application. Password sign-in and Google OIDC remain available. Google identity validation, explicit account linking, active-account checks, rate limits, session integrity, CSRF, permissions, tenant boundaries, and audit logging remain unchanged.

No user is required to enroll in or complete an MFA step. Legacy session keys are ignored. The historical `Authenticator` model is removed from current Django models; migration `0044_remove_authenticator` drops its table if and when an operator separately approves and applies it. This code change does not execute migrations or alter existing database records.

## Consequences

Existing authenticator ciphertext and recovery-code digests remain in the database until migration 0044 is deliberately applied. They are no longer read by Veyra. Historical migrations and the superseded decision 0003 remain for migration history and audit context. Existing passwords, Google identities, account state, sessions, and authorization records are preserved.

## Verification

Regression tests cover password login without factor enrollment, retired route unavailability, compatibility with legacy session keys, Google OIDC validation, and authenticated WebSocket session checks.
