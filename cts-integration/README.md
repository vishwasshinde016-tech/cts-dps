# CTS + DPS integration package

Everything the office needs to put DPS into the CTS app on the one database `cov_monitoring`.

| What | File | Who uses it |
|---|---|---|
| The one database script | [`db/cts-db-update.sql`](db/cts-db-update.sql) | The DBA runs it once (its header says how) |
| Its rollback | [`db/cts-db-rollback.sql`](db/cts-db-rollback.sql) | The DBA, only if the update failed or is abandoned |
| The DBA's instructions | [`db/README-DBA.md`](db/README-DBA.md) | The DBA: what the script does, each table, rights, checks (its test is `test/test-db-script.sh` here) |
| The integration guide (PDF) | [`CTS-DPS-INTEGRATION-GUIDE.pdf`](CTS-DPS-INTEGRATION-GUIDE.pdf) | Everyone: how many APIs, every flow with diagrams, errors, database, settings, hand-over |
| The Copilot prompt | [`COPILOT-PROMPT.md`](COPILOT-PROMPT.md) | A developer gives it to GitHub Copilot in the office CTS app (18 new files, 4 edited) |
| Database script test | [`test/test-db-script.sh`](test/test-db-script.sh) | CI (office schema) and the DBA on a copy of the database |
| End-to-end test | [`test/cts_integration_test.py`](test/cts_integration_test.py) | Anyone, against a running test environment |
| Prompt builder / checker | [`tools/copilot_prompt.py`](tools/copilot_prompt.py) | Rebuild the prompt after a code change, and prove it |

## The design (the architect's one API)

CTS sends a document with **one call**, `POST /dps/v1/documents`. DPS answers with **one signed callback**,
`POST /api/v1/dps/callbacks`, and asks CTS nothing else. The two share the one database. DPS keeps its jobs and
results in its own 7 `dps_*` tables. It writes documents, approved figures and audit rows into the 3 CTS tables
built for them, using only columns it adds. It reads a CP's approved covenants and loan currency, read-only, from
the CTS tables.

## What the prompt adds to the CTS app

* **covenant-service:** 8 classes in `com.crisil.covenant.dps` (the one call, the callback, the screens' API) with
  their tests, and the `covenant.dps` settings in `application.yml` (off by default).
* **Covenant Onboarding:** "Upload agreement". Agreement covenants in the library show the agreement's value beside
  the library's, and the person picks; the others are listed with "Add as custom".
* **Monitoring, Assess CP:** "Upload statement", a "Documents read by DPS" box, and what a certificate declared under
  each covenant's status. The existing "Upload certificate" also sends the certificate to DPS.

It changes nothing else in the CTS app. (The office's separate decision to remove the ML threshold flow is not in
this prompt.)

## Order in the office

1. **DBA:** on AWS RDS, set `log_bin_trust_function_creators = 1` in the parameter group, take a snapshot, and stop
   covenant-service and DPS. Then run `db/cts-db-update.sql` with the `dps_app` password filled in. Check the last
   result sets.
2. **Developer:** give `COPILOT-PROMPT.md` to Copilot in the CTS repo, then run its Verify steps.
3. **Configuration:** covenant-service needs `DPS_ENABLED=true`, `DPS_BASE_URL`, `DPS_TOKEN` and
   `DPS_CALLBACK_SECRET`. DPS needs its database URL with `dps_app`, `DPS_CORE_BASE_URL` (covenant-service, direct)
   and `DPS_EVENTS_PUSH_PATH=/api/v1/dps/callbacks`.
4. **Test:** run `test/cts_integration_test.py` against the environment. It must end with `0 failed`.

## How this package was tested (29 Nov 2026)

* A MySQL 8.4 database loaded from the office dumps, with binary logging on and no shortcut settings.
* The update, the stop guards, a second run, the `dps_app` rights, the triggers, the rollback (also after a partial
  run), and a run by an account without SUPER (the RDS case). All passed.
* The prompt applied by `tools/copilot_prompt.py apply` to the CTS app as received, which gives the tested app
  file for file. That copy was built, and its CTS tests were compared with the clean app: the integration adds no
  failing test.
* That build was run on the office-like database with DPS as `dps_app`, then `test/cts_integration_test.py` was
  run against it: 178 passed, 0 failed, 2 skipped (the gateway's dev mode; a GBP statement on an INR loan).
* Rebuild and prove the prompt after a code change:
  `python tools/copilot_prompt.py build --clean <office app> --integrated <tested app> > COPILOT-PROMPT.md`, then
  `apply --prompt COPILOT-PROMPT.md --target <fresh office copy>` and `check --integrated <tested app> --target
  <that copy>`, which must print `IDENTICAL`.
