# Security

Use local synthetic industrial data. Keep the default HTTP console bound to loopback. Use TLS, scoped identities, restricted networks and secret storage before adapting the stack for shared use.

- Bootstrap uses one randomly generated password per account and Argon2id storage.
- Bearer access tokens expire after 15 minutes. Refresh tokens are stored as SHA-256 digests, rotated in a transaction and revoked on sign-out when the API is reachable.
- Sensitive operations check server-side permissions. Replay approval requires a different requester and approver.
- The gateway checks the factory key and throttles ingest and login with Redis. Imported XML disables DTDs and entity references.
- Audit and security records have read-only application endpoints. Database owners retain administrative access.
- The copilot exports a bounded set of generated evidence fields and an approved repository runbook when explicitly invoked. Analysts review provider drafts.
- Production gaps include TLS and secrets provisioning, tenant isolation, credential lifecycle management, stronger rate-limit policy and audit retention enforcement.

Report vulnerabilities privately to the repository maintainer. Use a fresh, isolated lab when verifying behavior.
