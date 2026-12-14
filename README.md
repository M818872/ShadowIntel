# ShadowIntel
Local-first OSINT and cyber threat intelligence investigation workspace.

## Quick start
```bash
git clone https://github.com/M818872/ShadowIntel.git
cd ShadowIntel
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```
Open http://localhost:8501. Create a case or load the synthetic demo, collect public DNS/RDAP records, review evidence, map relationships, and export a Markdown report.

Optional AI: start Ollama locally and install llama3.2:3b. AI output is an unverified analyst aid, not a finding. Only send non-sensitive evidence to the local model.

## Method
Define an intelligence question, collect public infrastructure records, preserve source and UTC timestamp with SHA-256, corroborate claims, document uncertainty, and export findings. Shared infrastructure is not proof of common ownership or malicious activity.

## Tests
`python -m unittest discover -s tests -v`

## Scope
Passive public infrastructure research only. No private-person tracking, credential collection, port scanning or exploitation. Local single-user application; do not expose it publicly without authentication and deployment hardening. Hashes verify stored content, not source truth or legal chain of custody. Live services may rate-limit or fail.

See docs/sample-investigation.md for a synthetic example.

## Expanded workspace
The dark dashboard includes case creation and a synthetic training case. Certificate intelligence queries crt.sh for exact-domain certificate records (up to 50). Image verification extracts non-identifying metadata and hashes authorized images locally. Evidence can be filtered and exported as JSON; reports can be downloaded as PDF or Markdown.

Update an existing clone with git pull, reinstall requirements, and restart Streamlit. The SQLite database remains local. External services may fail; no live results are fabricated. AI is a local summarizer, not an autonomous agent. Image metadata does not prove authenticity. This is a local research workspace, not a production multi-user service.
