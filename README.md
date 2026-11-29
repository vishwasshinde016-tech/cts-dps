# CTS DPS (Document Processing Service)

The Python service that reads loan documents for the CTS covenant tracking system, built to the architect's design:
CTS sends a document with **one call** (`POST /dps/v1/documents`) and DPS answers with **one signed callback**
(`POST /api/v1/dps/callbacks`); DPS asks CTS nothing else. Both share the CTS MySQL database `cov_monitoring`: DPS
keeps its jobs and results in 7 `dps_*` tables and reads a CP's approved covenants and loan currency, read only,
from the CTS tables. A Python worker polls the job queue; each job runs in its own CrewAI Flow; one Document Agent
with several skills reads the document with rules and AI.

The database script for the CTS database is `cts-integration/db/cts-db-update.sql` (with its rollback and tests).

**New here?** Install, check and demo in 20 minutes: [docs/cts-dps/install-and-demo.md](docs/cts-dps/install-and-demo.md).
One command installs everything (packages, OCR model, optional Docling and Langfuse, also offline):
`powershell -NoProfile -ExecutionPolicy Bypass -File dps\scripts\setup.ps1 [-Heavy] [-Observability] [-Offline]`.

Copied on 18 Nov 2026 from `Vishwas2311/loan-covenant-platform`, branch `feat/dps-v2-phase1`, commit `55996cc`.

## Folders

| Folder | What it is |
| --- | --- |
| `dps/` | The service: `src/dps` (code), `tests/`, `migrations/` (database), `Dockerfile`, `pyproject.toml` |
| `contracts/` | The agreed interfaces: job API, result schema, page-model schema, the result callback to CTS, error codes |
| `deploy/` | Running on the bank VM: `docker-compose.cts-dps.yml`, alerts, model routes example; `observability/`: Langfuse for traces on a laptop |
| `docs/cts-dps/` | Design, schema explained, runbook, go-live, model inventory, check against the architect |
| `golden-set/` | Labelled sample agreements and statements used to measure extraction quality |

## Where each architect point lives

| Architect asked for | Code |
| --- | --- |
| The one API and its job queue | `dps/src/dps/api/one_api.py`, `dps/src/dps/api/jobs.py` |
| Python worker polls the job queue | `dps/src/dps/worker.py`, `dps/src/dps/jobs.py` |
| CrewAI Flow per job, isolated context | `dps/src/dps/flows/skill_job.py` (one pipeline for every job type) |
| One agent, many skills and tools | `dps/src/dps/agent/document_agent.py`, `dps/src/dps/skills/*/pack.yaml` |
| One call in, one callback out: DPS asks CTS nothing | `dps/src/dps/api/one_api.py`, `dps/src/dps/callback.py`, `dps/src/dps/cts_data.py` |
| Schema of the extraction tool | `contracts/schemas/page-model.json`, `contracts/schemas/result.json` |
| PDF (text or image), Excel, Word | `dps/src/dps/parse/engine.py`, `dps/src/dps/parse/page_model.py` |
| Data quality, confidence | `dps/src/dps/scoring/`, page `quality` in the page model |
| Logging, exceptions | `dps/src/dps/ops/observability.py`, `dps/src/dps/contract/catalogues/errors.yaml` |
| Traceability and observability (traces) | OpenTelemetry spans in `dps/src/dps/ops/observability.py`, `agent/gateway.py`, `skills/runner.py`; Langfuse in `deploy/observability/`; guide `docs/cts-dps/observability-demo.md` |
| Model calls (Azure GPT) | `dps/src/dps/agent/gateway.py` (budget, masking, retries, call log) |

## Run the tests

```bash
cd dps
python -m venv C:\Users\vishw\.venvs\cts-dps        # kept outside OneDrive
C:\Users\vishw\.venvs\cts-dps\Scripts\python -m pip install -e ".[worker,dev]"
C:\Users\vishw\.venvs\cts-dps\Scripts\python -m pytest
```

## Turn on the Azure model

Copy `dps/.env.example` to `dps/.env` and fill in the Azure values yourself. The `.env` file was not copied here on
purpose: it holds the API key and this folder syncs to OneDrive. Move `.env` aside while running the tests, or the
tests pick up the live model settings.

## Older parts still inside

Every job type that reads a document runs in one pipeline, the skills flow (`flows/skill_job.py`, `skills/runner.py`),
with one skill pack per job type; `EXTRACT_STATEMENT` uses the statement reader in `skills/statement_lines/reader.py`.
The only API is the CTS job API (`contracts/dps-jobs-api.yaml`); the earlier Covenexa code was removed (full review
WP7, 20 Nov 2026).
