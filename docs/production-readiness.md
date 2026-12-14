# Commercial release gates

Current status: local single-user prototype; not approved for public deployment.

- Implement identity provider integration, MFA, organization-scoped authorization and tenant isolation tests.
- Migrate SQLite to PostgreSQL with versioned migrations and tested backups/restores.
- Add durable job queue, quotas, timeouts, egress restrictions and provider licensing review.
- Add audit events, evidence retention and deletion controls, encryption and secrets management.
- Add threat modeling, dependency scanning, browser end-to-end tests and independent penetration testing.
- Deploy behind TLS with monitoring, incident response, rollback and recovery procedures.
- Validate accessibility, user workflows and data accuracy with pilot customers before commercial release.

Design: neutral light surfaces, navy navigation, cobalt actions, semantic status colors with text labels. Inspired by IBM Carbon and Atlassian color guidance; not a claim of WCAG certification.
