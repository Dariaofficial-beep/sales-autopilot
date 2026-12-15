# Security

Українською: [SECURITY.uk.md](SECURITY.uk.md)

## Reporting a problem

Please do **not** open a public issue for a security problem. Use GitHub's private report instead: **Security > Report a vulnerability** on this repository. You get an answer within 7 days.

## How the project keeps you safe

- No API keys, tokens or personal data live in this repository. Keys stay in your Make connections; a test fails the build if a secret pattern appears.
- Your own settings (`config/*.yaml`, `MY-NEXT-STEPS.md`, `make/blueprints-local/`) are git-ignored.
- The integration hub (scenario 18) rejects calls without your secret key. Never put that key in website JavaScript; rotate it if it leaks.
- Only scenario 03 can send email or SMS, and only to contacts a human approved.

## If you leaked a key

Revoke it at the provider (HubSpot, Apollo, Anthropic, Telegram, Twilio), create a new one, update the Make connection. Deleting a commit does not remove a secret from Git history or from forks.
