# Configuration and API

## Configuration

Set server-side values in a private `.env` file or through the service manager. Never store secrets in frontend variables or version control. Restart the API after changes.

| Setting | Default | Behavior |
| --- | --- | --- |
| DATABASE_PATH | shadowintel.db | Native database. Compose fixes this at /data/shadowintel.db in its named volume. |
| PORT | 3000 | Native development port or Compose host port. |
| COOKIE_SECURE | 0 | Set to 1 behind HTTPS. |
| GEMINI_API_KEY | empty | Optional server key shared across workspaces by all analysts and admins. Leave blank to use a one-request key from the form. |
| OLLAMA_URL | http://127.0.0.1:11434 | Operator-controlled server. Compose defaults to the host gateway. For the AI profile use http://ollama:11434. |
| OLLAMA_MODEL | llama3.2:3b | Local model with structured JSON output support. |
| VT_API_KEY | empty | Optional VirusTotal API v3 key. Check commercial licensing before use. |
| OTX_API_KEY | empty | Optional AlienVault Open Threat Exchange key. |

## Collection and interpretation

Use only authorized public indicators. Queries disclose an indicator and the server's connection to the selected services. Manual source URLs are labels and are never fetched. Provider response sizes and timeouts are bounded. Redirects are disabled. The API returns separate new-record, duplicate, empty-result and provider-error counts or lists. A timeout, missing key or rejected request does not create evidence. A successful DNS answer with no matching mail policy records a dated negative observation.

| Kind | Source and submitted data | Stored interpretation and limits |
| --- | --- | --- |
| domain | Google DNS over HTTPS for the domain and DMARC. IANA RDAP bootstrap, followed by the HTTPS registry for that suffix. | A, AAAA, MX, NS, TXT, CAA and DS data, DMARC and selected RDAP fields. Timestamps and handles exclude personal registration contacts. Subdomains may have no registration. |
| email | Google DNS for the exact domain, policy labels and optional single DKIM selector | MX including null MX, SPF all mechanism, DMARC policy, DKIM key presence, MTA-STS and TLS reporting markers. No delivery attempts, full SPF expansion, inherited DMARC evaluation, policy download or signature validation. |
| certificate | crt.sh for one domain | Up to 50 exact-name certificate transparency entries. Issuance and validity dates do not prove current deployment or ownership. Large responses may exceed the 8 MB limit. |
| ip | RIPEstat network-info for one global IP | Origin ASNs and prefix as reported. An optional local comparison downloads the public Spamhaus DROP IPv4 or IPv6 feed without submitting the queried address to Spamhaus. The process caches each feed for one hour. A missing match cannot establish safety. |
| asn | RIPEstat as-overview for a numeric ASN with optional AS prefix | Holder and reported announcement status. |
| company | GLEIF legal name search | Up to ten legal names, LEIs, jurisdictions and statuses. Matching names are candidates for review. |
| news | BBC Business and Technology RSS feeds | Server-side, case-insensitive phrase matching in titles or summaries. Up to 15 current entries per feed. This search has no historical archive. |
| reputation option | VirusTotal and AlienVault OTX for one domain or global IP | Analysis counts and reputation or pulse count. Missing keys are named individually. Treat detections as context and check provider terms. |

Review [Spamhaus DROP terms](https://www.spamhaus.org/drop/terms/) and other providers' conditions before collecting or redistributing data. Public metadata may still be sensitive.

For file analysis, the server inspects up to 10 MiB of bytes without execution or external uploads. PNG, JPEG, GIF and WebP are limited to 20 megapixels. Dimensions, color mode, EXIF/ICC presence, entropy, SHA-256 and SHA-512 can be retained. No identifying EXIF fields are extracted. Other formats are classified by a short signature or UTF-8 check. This is metadata inspection, not malware detection. Preserve originals outside the app when required.

## Evidence model

Each observation stores the citation, subject, relation, object, selected content, capture time in UTC, origin and case. Exact duplicates match the case, origin, citation, subject, relation, object and content digest. A changed value creates a separate record. Provider evidence contains a projection of the response. A raw HTTP archive is not retained. Repeated citations may share an upstream source. Common addresses or hashes are leads for further review.

The content checksum hashes the UTF-8 stored content. The record fingerprint hashes a compact ordered JSON array of ID, case ID, source, subject, relation, object, content checksum, collection time and origin. A local database writer could replace both bytes and hashes. These checks detect inconsistency against a local baseline. They do not establish source truth or legal chain of custody. Invalid records remain visible and flagged, but are excluded from the graph, correlations, new citations and model input. Timeline entries use recording dates, not incident dates.

## AI providers

**Gemini** is preselected in the browser. No evidence leaves the server until an analyst submits an approved request. The case response includes `gemini_choices` for editors. Each entry contains the record ID, subject (up to 220 characters), relation (120) and observation (300). A deterministic policy check replaces the observed value when available. File metadata, local and synthetic citations, and records with failed integrity checks are excluded. The application sends the displayed selection, the task, optional focus and fixed analysis instructions to Google's generateContent endpoint. It excludes the case question, source field and raw evidence excerpts.

The UI can submit a one-request key to the ShadowIntel server on loopback or HTTPS. Use a trusted deployment. The server sends the key in Google's authentication header and does not save it in SQLite or the audit log. Disable request-body and sensitive header logging in proxies and monitoring. A server key takes precedence and is never sent to the browser. Restrict it to the Gemini API and monitor the shared quota. ShadowIntel cannot tell which projects have billing enabled. Review Google's [pricing](https://ai.google.dev/gemini-api/docs/pricing) and [terms](https://ai.google.dev/gemini-api/terms). Unpaid submissions may be reviewed by humans. Do not submit sensitive, personal or confidential information. Google requires paid services for API clients made available to users in the EEA, Switzerland or the UK.

**Ollama** receives the case question, optional focus and bounded excerpts of up to 20 recent intact records. For mail policies the server includes deterministic checks. Existing API clients that omit the provider continue to use Ollama.

Both providers return structured drafts. The API checks citations against the exact input set and constructs quoted observations from case data. The model cannot invoke tools, collect new indicators or save findings. A valid citation can still be misinterpreted. Check contradictions and prompt injection independently. Requests never switch providers on failure.

## HTTP contract

The compiled application uses the same origin. API clients retain the HttpOnly session cookie and send `X-ShadowIntel: local` on writes. Use JSON objects except for the multipart file endpoint. A client can include `X-User` with its current numeric user ID to reject stale tab requests. Authentication and tenant are always derived from the server session. JSON bodies are limited to 100,000 bytes when a length is supplied. Overall requests are limited to 11 MiB.

| Method and path | Inputs or response |
| --- | --- |
| GET /health | Database readiness. Public. |
| POST /api/login | workspace, username, password. Issues an eight-hour session. |
| GET /api/me | User, role, workspace, model and configuration booleans. |
| POST /api/logout | Empty JSON object. Revokes this session. |
| POST /api/password | current, password. |
| GET or POST /api/members | Admin. Create with username, role and password. Update with username, role and boolean enabled. |
| GET /api/audit | Admin. Newest 100 events. Use before with the oldest returned ID for the next page. |
| GET or POST /api/cases | List authorized cases. Create with title and question or a single domain to derive the question. Returns id. |
| GET /api/cases/{id} | Case, evidence, findings, stats and automated insights. |
| POST /api/cases/{id} | Use one of the actions below. |
| POST /api/cases/{id}/file | Multipart file field. Add save=yes to preserve metadata. |
| GET /api/cases/{id}/integrity | Record IDs and verification booleans. |
| POST /api/cases/{id}/assistant | provider of ollama (API default) or gemini. mode of summary, gaps or brief. Optional question up to 500 characters. Returns a draft requiring review. |
| GET /api/cases/{id}/report | format of pdf (default), csv, json or md. Returns an attachment. |

For Gemini, send `provider` set to `gemini`, `consent` set to boolean true, and `selection` containing 1–20 distinct objects copied exactly from that case's `gemini_choices`. The server rechecks each item against the current case. Pass `api_key` only if no operator key is configured. Never put keys in URLs. The audit log records the requested provider and mode. Provider rejection, unavailability and quota failures return 503 with a sanitized message.

Case actions accept these request shapes.

```json
{"action":"collect","kind":"domain","target":"example.com","email":true,"certificates":true,"reputation":false}
```

```json
{"action":"collect","kind":"email","target":"example.com","selector":"default"}
```

```json
{"action":"collect","kind":"ip","target":"8.8.8.8","drop":true}
```

```json
{"action":"evidence","source":"https://example.org","subject":"example.org","relation":"displays","object":"page heading","content":"Example Domain"}
```

```json
{"action":"finding","claim":"The heading was present in the cited excerpt.","confidence":"Low","refs":[1]}
```

Substitute actual record IDs. Confidence accepts Low, Medium or High. The same collection action accepts certificate, asn, company and news. CSV prefixes formula-like strings with an apostrophe. JSON preserves original strings and is preferable for programmatic review. PDF uses embedded Vera fonts with limited script coverage.

Errors use a JSON error string. Validation returns 400, authentication 401, access denial 403, missing or unauthorized case 404, oversized request 413, wrong media 415, rate limiting 429 and unavailable AI 503. Multi-provider collection can return 200 with individual errors. Login allows 15 attempts per source address in five minutes. Password changes allow five per user in five minutes. Per minute, each user can initiate 12 collections, 15 file operations, five AI requests and 20 exports.
