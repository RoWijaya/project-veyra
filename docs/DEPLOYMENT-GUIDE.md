# Deployment guide

This is a release checklist, not evidence that a hosted deployment has passed. The detailed staging image, configuration, recovery, and rollback procedures are in [Deployment](DEPLOYMENT.md), [Environment](ENVIRONMENT.md), and [Hosted staging runbook](HOSTED-STAGING-RUNBOOK.md).

## Local and disposable testing

Use the Compose development services and process-scoped credentials described in [Installation](INSTALLATION-AND-SETUP.md). Use unique project names, networks, and tmpfs or disposable volumes for integration tests. Never point a test process at hosted PostgreSQL, Redis, SMTP, payment, or QStash services.

## Preview acceptance

- Review and record the exact commit and image/deployment identity.
- Verify Preview-only secrets and exact host/origin allowlists in Vercel without printing values.
- Verify PostgreSQL `sslmode=verify-full` and trusted CA, Redis TLS, Django `DEBUG=0`, secure cookies, and QStash signature configuration.
- Use isolated synthetic accounts and approved provider sandboxes. Validate one end-to-end workflow per enabled integration.
- Confirm worker heartbeats, queue age, alerts, health/readiness, and rollback artifact.

## Production gate

Keep Production changes separate. Confirm backups and a restore drill, independent secrets/keys, merchant approval, TLS and WSS, email sender, workers, alerting, support ownership, and a rehearsed rollback. Apply migrations only after a reviewed plan and explicit release approval. This repository assessment did not access or change hosted settings.

