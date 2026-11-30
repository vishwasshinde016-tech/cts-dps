# Moved: everything for the CTS integration is in `cts-integration/`

The hand-over for the CTS developer and the DBA is in one folder: [`cts-integration/`](../../../cts-integration/).

| File | For |
|---|---|
| `CTS-DPS-INTEGRATION-GUIDE.pdf` | Everyone: the one API, every request and response field, each screen's calls, rules |
| `COPILOT-PROMPT.md` | The CTS developer: the CTS code changes, for GitHub Copilot |
| `db/README-DBA.md`, `db/cts-db-update.sql`, `db/cts-db-rollback.sql` | The DBA |
| `test/` | Whoever checks the environment: the end-to-end test and the DB script test |

The older files that were here (the API reference of 23 Nov 2026, the first prompt and patch) described the API
before the one-API design and were removed on 30 Nov 2026 so that nobody follows them by mistake.
