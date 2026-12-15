# ShadowIntel

ShadowIntel is a self-hosted workspace for authorized public-source investigations. Analysts can collect records, inspect files locally, follow relationships, review policy checks and write findings with traceable citations. React and TypeScript share one origin with a Flask API. SQLite stores cases, evidence, findings, accounts, sessions and audit events.

The previous Streamlit and JavaScript clients have been consolidated into this application. **Stop old servers before upgrading.** A legacy server could bypass the new access controls. Read [Upgrade and recovery](docs/operations.md) first if you already have a database. A fresh Docker volume will not automatically contain your old cases.

## Fresh installation on Linux Mint 22.x

These commands target the standard Ubuntu-based edition and its Docker packages. If you already have Docker Engine with Compose v2, skip the package installation. Use the branch below for review.

```bash
sudo apt update
sudo apt install -y git curl docker.io docker-compose-v2
sudo systemctl enable --now docker
git clone --branch feature/investigation-workspace https://github.com/M818872/ShadowIntel.git
cd ShadowIntel
umask 077
cp .env.example .env
sudo docker compose build
sudo docker compose run --rm app python app.py init
sudo docker compose up -d --wait
curl -fsS http://127.0.0.1:3000/health
```

Set a unique 14–256 character administrator password when prompted. Open **http://127.0.0.1:3000** and sign in to workspace `default` as `admin`. Create individual accounts in **Administration**. The app binds to loopback by default. The container runs as UID 10001 with a read-only root filesystem and a named database volume. No cloud AI account or third-party key is required.

Use `sudo docker compose logs --tail=80 app` for startup diagnostics and `sudo docker compose stop` to stop the service. Keep the same Compose project name and volume when upgrading. Removing the volume destroys the investigations.

### Use Google Gemini without Ollama

For an existing installation on `feature/investigation-workspace`, run `git pull --ff-only` and `sudo docker compose up -d --build --wait app` in your existing project directory. Keep the same Compose project name, database volume and .env file. Skip administrator initialization on an existing database.

1. Get a key for an eligible free-tier project in [Google AI Studio](https://aistudio.google.com/api-keys). Check the project's billing status and quota. ShadowIntel cannot determine whether a key is billed.
2. In a case with public evidence, open **AI assistant** on localhost or HTTPS. Choose **Google Gemini** and paste the key in the masked field. No local model or configuration file change is needed.
3. Pick the task and select 1–20 public observations. Review every selected field and your optional focus text. Approve sharing, then choose **Send to Gemini**. ShadowIntel sends one request and clears the key field.

Gemini 3.5 Flash-Lite has a [limited free tier](https://ai.google.dev/gemini-api/docs/pricing) where eligible. Google may review free-tier submissions and use them to improve products. **Never send personal, sensitive or confidential information.** Follow [Google's terms](https://ai.google.dev/gemini-api/terms), including region and age restrictions. Paid projects may incur charges. For private cases use local analysis or the built-in assessments.

### Optional Ollama service

The Compose profile runs Ollama on the internal network without publishing its port. Allow space for the image and model. CPU inference can take over a minute. In the fresh installation above, run the following once.

```bash
printf '\nOLLAMA_URL=http://ollama:11434\n' >> .env
sudo docker compose --profile ai up -d --wait
sudo docker compose exec ollama ollama pull llama3.2:3b
sudo docker compose exec ollama ollama list
```

Choose **Ollama** under **AI assistant** in a populated case. Review the quoted records, the model's interpretation, limitations and suggested check. A valid citation identifies a record. It does not establish that the model reasoned correctly. Only analysts can turn their assessment into a saved finding.

### Native development

Use Python 3.12, SQLite 3.35+ and Node.js 24 with npm. On Mint 22, `sudo apt install -y python3-venv git` supplies the Python environment. With Node 24 available, run these commands from the checkout. For an existing database, follow the upgrade guide before running `init`.

```bash
umask 077
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
npm --prefix frontend ci
npm --prefix frontend run build
python app.py init
python app.py serve
```

The local development server listens on loopback port 3000. For live frontend editing, run `npm --prefix frontend run dev` in another terminal with the API on 3000. For local Ollama use its default loopback address, start `ollama serve` if needed and run `ollama pull llama3.2:3b`.

## Analyst workflow

1. Create a case with a specific question, or use **Investigate a domain** to create a case and request DNS and RDAP together.
2. Use **Collection** for passive public records, manually cited excerpts and local file analysis. Some providers can time out or return no matches. Review the per-provider status after collection.
3. Search and filter **Evidence vault**, open the source, check stored content and verify integrity. **Relationships** supports zoom, fit, node dragging, entity filtering and opening edge citations. **Timeline** sorts by recording time in UTC.
4. Review automated checks and correlations in **Assessments**. Select intact records in this case, explain the finding and set confidence. Use **AI assistant** only for data approved for the selected provider.
5. Use **Reports** for paginated PDF, spreadsheet CSV, Markdown, or a full JSON case snapshot. Store downloads securely.

See [a reproducible investigation](docs/sample-investigation.md), [provider behavior, API and configuration](docs/reference.md), [backup, recovery and access management](docs/operations.md), and [deployment boundaries](docs/production-readiness.md).

## Verification

Use a native development environment with the virtual environment activated. Browser tests launch a separate loopback server on port 5179 and a temporary database. The tests never require provider secrets or a running Ollama server.

```bash
python -m unittest discover -s tests -v
cd frontend
npm ci
npm run build
npx playwright install --with-deps chromium
npm test
```

On a machine with a compatible Chromium already installed, use `CHROMIUM_PATH=/usr/bin/chromium npm test` in place of the browser installation and final test command. The GitHub workflow also builds Compose and probes its health endpoint.
