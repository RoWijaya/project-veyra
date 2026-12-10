# Veyra submission checklist

## Source and evidence

- [ ] Review the complete branch diff and preserve existing user changes.
- [ ] Record the submitted commit and confirm no local secret files are included.
- [ ] Attach the final Django test, system-check, migration-drift and dependency results from [Testing](TESTING.md).
- [ ] Label mocked provider results as simulated; do not present them as live payment evidence.
- [ ] Capture screenshots only from a seeded disposable demonstration environment. Mask account identifiers and private data.

## Product demonstration

- [ ] Use [the video script](VIDEO-DEMONSTRATION-SCRIPT.md) and mark unavailable or sandbox-only features before recording.
- [ ] Demonstrate business scope and a restricted staff account with separate synthetic identities.
- [ ] Show guest order, POS, kitchen/bar, inventory, and report workflows only when they work in the chosen environment.
- [ ] Label payment flows as mock or approved sandbox; never make a real payment.

## Deployment evidence

- [ ] Keep Preview and Production secrets separate. Do not place secrets in source, screenshots, or chat.
- [ ] Complete staging backup/restore, worker, mail, TLS, WSS, payment sandbox and rollback checks.
- [ ] Obtain explicit approval before a Production release.

## Known limitations to disclose

- [ ] Email verification and MFA are retired by product decision.
- [ ] Live Google consent, provider settlement, hosted mail, storage, physical printers and screen-reader acceptance remain external gates where listed in [Feature status](FEATURE-STATUS.md).
- [ ] State exact local test totals and do not claim a live penetration test.

