# Deployment boundaries

This release targets a trusted single host or small internal team. A host operator can read all tenants. SQLite stores all tenants in one file and serializes writes. Requests load a case into memory. The graph shows at most 150 recent matching links. Each process performs bounded synchronous collection and inference. Plan capacity before importing large archives.

## Controls in this release

- Required local accounts, scrypt password hashes, expiring opaque session cookies and server-side revocation.
- Workspace-scoped queries, case authorization before child access, role checks, scoped audit history and login throttling.
- Same-origin API, custom request header on writes, strict SameSite cookies, CSP, frame protection and no-store responses.
- Fixed provider integrations and IANA registry discovery, no arbitrary URL fetches, no shell or network tools exposed to the model.
- Integrity checks, versioned SQLite migration, pre-upgrade backup and non-overwriting restore.
- Loopback Compose publishing, dropped capabilities, non-root service and read-only root filesystem.

## Before exposing to a larger audience

1. Terminate TLS at a trusted reverse proxy, enable Secure cookies, set request and concurrency limits and restrict network access. Allow sufficient time for Ollama. Keep the model server private and restrict outbound destinations.
2. Assess SSO and MFA, formal access reviews, account recovery, identity lifecycle and stronger separation between tenants.
3. Encrypt disks and backups, manage secrets outside source control and define evidence retention, legal holds, export and deletion procedures. This app has no automatic purge or immutable audit storage.
4. Forward security events to protected storage and exercise backup recovery, monitoring, incident response and rollback. Audit entries are application records, not tamper-proof logs.
5. Review dependencies, provider licensing, privacy, accessibility and deployment configuration. Commission independent security testing. Evaluate database and durable queue requirements for heavier use.

Do not expose the development server, old Streamlit clients or an unauthenticated Ollama endpoint to the internet.
