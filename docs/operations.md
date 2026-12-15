# Operator guide

## Preserve an existing installation

Stop all old Streamlit and Flask processes, check the active database path and make a separate backup. Run the following from the old checkout with SQLite installed. Use a fresh backup name.

```bash
sudo apt install -y sqlite3
umask 077
test -f shadowintel.db && test ! -e ../shadowintel-before-upgrade.db && \
  sqlite3 shadowintel.db ".backup '../shadowintel-before-upgrade.db'"
sqlite3 -readonly ../shadowintel-before-upgrade.db 'PRAGMA integrity_check; SELECT count(*) FROM cases; SELECT count(*) FROM evidence; SELECT count(*) FROM findings;'
```

Keep the old checkout offline. Use a second checkout for the new version. Verify the backup returns `ok` and the expected counts. Copy the backup to secure storage before continuing.

### Import into a new Docker volume

Follow the Mint installation through the build step. **Before starting the app or running init**, use the following commands with the trusted backup beside the new checkout. A distinct project name avoids accidentally using a previous volume. Keep using that project name for all later commands.

```bash
sudo docker compose -p shadowintel-upgrade run --rm -T app python app.py restore < ../shadowintel-before-upgrade.db
sudo docker compose -p shadowintel-upgrade run --rm app python app.py init
sudo docker compose -p shadowintel-upgrade up -d --wait
```

For native use, set `DATABASE_PATH` to a new private path in `.env`, then run `python app.py restore < ../shadowintel-before-upgrade.db` followed by `python app.py init`. Native upgrades can also open the original file in place after backup.

On first open of a legacy database, the app writes a SQLite backup beside it with suffix `.pre-v1.bak`, then upgrades in a transaction. Keep sufficient free space. It refuses to overwrite an existing migration backup. If migration fails, inspect that backup and the database version before retrying. The original IDs, content, SHA-256 values, collection times and citations remain unchanged. Existing cases enter the **default** workspace. The new record fingerprint starts at migration. Missing legacy timestamps remain unknown. The old shared Basic password no longer grants access.

Check case counts, inspect several old citations and use **Verify integrity**. For rollback, stop the new deployment and restore the separately retained pre-upgrade file to a private copy of the old installation. Never point an unauthenticated legacy process at the upgraded database. Changes made after the backup are absent from the rollback copy.

## Backup and restore

The following examples assume the default project. Add the same `-p` option used at installation if different. Backups contain all tenants, hashes, case material and audit data. Encrypt them and tightly restrict access. The application does not store original uploads. Back up those files separately according to your retention policy.

```bash
umask 077
backup="shadowintel-$(date -u +%Y%m%dT%H%M%SZ).db"
sudo docker compose exec -T app python app.py backup > "$backup"
sqlite3 -readonly "$backup" 'PRAGMA integrity_check;'
```

Rehearse recovery into an unused project and port. Import **only trusted backups**. The app checks the schema version and SQLite consistency, refuses to replace an existing file and revokes sessions on restore. A current backup already contains the administrator. Skip initialization.

```bash
sudo docker compose -p shadowintel-recovery build
sudo docker compose -p shadowintel-recovery run --rm -T app python app.py restore < "$backup"
sudo env PORT=3010 docker compose -p shadowintel-recovery up -d --wait
curl -fsS http://127.0.0.1:3010/health
```

For native backups use `python app.py backup > "$backup"`. To restore to an unused path use `DATABASE_PATH=recovered.db python app.py restore < "$backup"`. Use the same database path to serve the recovered data.

## Workspaces and access

Only a host operator can initialize a workspace or recover an administrator. Workspace names and usernames are case insensitive. They accept 1–64 ASCII letters, digits, dots, hyphens, underscores and @ signs and must begin with a letter or digit.

```bash
sudo docker compose exec app python app.py init --workspace research --username lead
sudo docker compose exec app python app.py reset-admin --workspace research --username lead
```

| Capability | Viewer | Analyst | Admin |
| --- | --- | --- | --- |
| Read cases, inspect links, verify records and export reports | Yes | Yes | Yes |
| Change own password | Yes | Yes | Yes |
| Create cases, collect, upload, run AI analysis and save findings | No | Yes | Yes |
| Add members, change roles, disable accounts and read audit history | No | No | Yes |

Access applies to all cases in one workspace. Create separate workspaces for separate clients. Use **Administration** to change other users' permissions. Changes revoke their sessions. A password change revokes other sessions. Administrators cannot disable themselves. Give each member a unique initial password through an approved secure channel.

## Troubleshooting

- A 401 means an invalid or expired session. Sign in with the correct workspace. When using plain loopback HTTP, keep `COOKIE_SECURE=0`.
- A 403 can indicate a read-only role, missing request header or cross-site submission. A 404 can mean a case is outside the current workspace.
- A 429 means a rate limit was reached. Wait for the configured window. Reverse proxies may share one source address.
- For a missing database after deployment check the Compose project name, volume and native `DATABASE_PATH`. Stop before initializing another workspace.
- For Gemini errors check the project in Google AI Studio, available quota, key restrictions and eligibility. Use a free-tier project if appropriate and keep confidential cases local. The server does not retry automatically.
- For Ollama failures check the model tag, `ollama list`, available memory and connectivity from the API process. Container localhost refers to the container. Use the Compose profile when a host service only listens on loopback.
- For provider errors check outbound HTTPS, provider terms, authentication, quotas and the exact query. After editing `.env`, recreate the service with `sudo docker compose up -d --wait` and include `--profile ai` before `up` when appropriate.
