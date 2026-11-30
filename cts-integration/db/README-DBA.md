# Database changes for CTS with DPS: instructions for the DBA

One script changes the CTS database `cov_monitoring` so this build (CTS with DPS) can run on it. It **only adds**:
no CTS column, constraint or row is changed or dropped. Run it once, before this build is started.

| File | What it is |
|---|---|
| `cts-db-update.sql` | The one script. Run it once. |
| `cts-db-rollback.sql` | Removes exactly what the update added. Use it only if the update fails or is abandoned. |
| `test-db-script.sh` | Optional: tests both scripts on a **copy** of the database first. |

## What the script does

It needs the CTS database as the office has it since 26 Nov 2026: `cov_applied_covenant` with `covenant_id`,
`onboarding_status`, `effective_date` and `maturity_date` (the office renamed `covenant_master_id` and `status`). A
check at the top stops the script, before any change, on an older database. `cov_applied_covenant` itself is not
changed: DPS only reads it.

1. **27 `dps_*` columns** (all NULL-able, so existing rows are untouched) on the 3 CTS tables DPS shares:
   * `cov_document_upload` (11): documents DPS reads; plus 1 index on `sha256`.
   * `cov_staging_value` (10): figures a person approved.
   * `cov_ops_audit` (6): DPS's audit rows and daily seals.
2. **7 new tables:** `dps_job`, `dps_run`, `dps_document_cp_link`, `dps_event_feed`, `dps_review_decision`,
   `dps_trace`, `dps_control`.
3. **3 rows:** 1 in `cov_data_source` and 2 in `cov_data_source_table`, all **inactive**. DPS's approved figures sit
   under them in `cov_staging_value`, so CTS's own ingestion never pulls them.
4. **4 triggers** that make `cov_ops_audit` and `dps_review_decision` append-only. CTS only ever inserts audit rows.
5. **The account `dps_app`**, the only login DPS uses:
   * full rights on its 7 tables, `cov_document_upload` and `cov_staging_value`;
   * insert and read only on `cov_ops_audit`;
   * read only on `cov_applied_covenant`, `cov_covenant_master` and `cov_credit_proposal_cache`;
   * nothing else (no other table, no `cov_users`, no CREATE or DROP).

Result: 7 more tables (the office RDS of 30 Nov 2026: 45 tables become 52).

## What each DPS table holds

DPS writes them as `dps_app`. covenant-service reads `dps_job`, `dps_run`, `dps_document_cp_link` and
`cov_document_upload` with its own login, to show a CP's documents.

| Table | What it holds |
|---|---|
| `dps_job` | One row per document job: type, status (QUEUED, RUNNING, RETRY_WAIT, DONE, NEEDS_REVIEW, FAILED, DEAD, CANCELLED), the worker's lease, attempts, the Idempotency-Key and CTS's clientReference. `document_id` references `cov_document_upload.id`. |
| `dps_run` | Each result of a job. `app_result_json` is the result in CTS terms, which the screens show. |
| `dps_document_cp_link` | The CPs a document belongs to (`unlinked_at` is set when it no longer does). `document_id` references `cov_document_upload.id`. |
| `dps_review_decision` | Every decision a reviewer took on a field. Append-only (2 triggers). |
| `dps_event_feed` | The events DPS sends to CTS in the one signed callback, in `seq` order. Never changed. |
| `dps_control` | Small control rows, one kind per `control_kind`: batch, tenant_limit, artifact, golden, push_cursor (how far the callback has been sent), leader (the scheduler lock), label_memory, ai_cache, ai_route_pause. |
| `dps_trace` | History and diagnostics, one kind per `trace_kind`: job_attempt, trace_event, ai_call (the model's request and answer), ai_usage (tokens and cost), tool_call. |

**Growth:** `dps_trace` grows fastest. With `DPS_DIAGNOSTICS_RETENTION_DAYS` set, DPS deletes `ai_call` and
`trace_event` rows older than that. Every other row is a bank record and is kept.

**The 3 shared CTS tables: DPS touches only its own rows.**
* `cov_document_upload`: the documents DPS received (`dps_status` set). CTS's own rows have `dps_status` NULL, and DPS
  never reads or changes them.
* `cov_staging_value`: approved figures, only under DPS's 2 data-source tables (`...0011` figures, `...0012`
  comparative columns). DPS never reads, replaces or deletes a row of another source.
* `cov_ops_audit`: audit rows, insert only.
* CTS never deletes `cov_document_upload` rows, so the 2 foreign keys from `dps_job` and `dps_document_cp_link` never
  block CTS. CTS's CP clean-up deletes `cov_staging_value` rows; no DPS table references them.

## Before you run it

1. **AWS RDS:** no account has the SUPER privilege, so first set `log_bin_trust_function_creators = 1` in the
   instance's DB parameter group. It is dynamic: no restart. Without it the script stops at the first trigger with
   `ERROR 1419`.
2. **Back up** `cov_monitoring` (an RDS snapshot).
3. **Stop** covenant-service and DPS. Step 1 copies data while it adds NOT NULL columns, and a write in between makes
   it fail.
4. **Your account needs:**
   * ALTER, CREATE, INDEX, REFERENCES, INSERT, UPDATE, SELECT and TRIGGER on `cov_monitoring`;
   * SELECT, INSERT, UPDATE and DELETE on `cov_monitoring` WITH GRANT OPTION (it grants them to `dps_app`);
   * CREATE USER, and SELECT on `mysql.user` (a check at the top makes sure `dps_app` does not exist yet).

   The RDS master user has all of these. For the rollback: ALTER, DROP, DELETE, SELECT and TRIGGER on `cov_monitoring`,
   CREATE USER and SELECT on `mysql.user`.
5. **Take the `dps_app` password from the vault** (12 characters or more). Make a copy of `cts-db-update.sql` and put
   the password in place of `REPLACE_WITH_THE_DPS_APP_PASSWORD_FROM_THE_VAULT` (one line, near the top). Delete the
   copy afterwards.

## Run it

```
mysql --database=cov_monitoring -u <dba account> -p < cts-db-update-copy.sql
```

The mysql client stops on the first error. The checks at the top stop the script **before any change** if:
* the password line was not changed;
* the database is not `cov_monitoring`, or a CTS table is missing;
* the script already ran, fully or in part.

Each check's comment in the script says why it stopped (`ERROR 1242` is the check firing).

## Check the result

The last result sets of the script must show:

| Check | Expected |
|---|---|
| dps tables | 7 |
| dps columns on CTS tables | 27 |
| triggers | 4 |
| `SHOW GRANTS FOR 'dps_app'@'%'` | the grants listed above |

## If it fails

Run `cts-db-rollback.sql` the same way (no password needed). It removes everything the update added, also after a
partial run, and gives back the database as it was. Fix the cause, then run the update again.

The rollback **refuses** (`ERROR 1242`, no change) once DPS has processed a document. From then on DPS's results and
audit rows are bank records, and removing them is a decision for the bank, not a rollback.

## After it

Give the `dps_app` password to whoever deploys DPS, for its database URL:

```
mysql+pymysql://dps_app:<password>@<db host>:3306/cov_monitoring
```

CTS keeps its own login, unchanged.

## How it was tested (29 and 30 Nov 2026)

The tests ran on MySQL 8.4 loaded from the office dumps (`cov_monitoring` and `cov_users`, with `cov_applied_covenant`
as the office RDS has it on 30 Nov 2026), with `lower_case_table_names=1` like the office server, binary logging on
and no shortcut settings. All of these passed:

* the stop checks, the update, a second run (stops, no change), every `dps_app` right and refusal;
* the triggers: an update and a delete on `cov_ops_audit` and `dps_review_decision` are refused, even for root;
* `cov_applied_covenant` is untouched (structure and data), and an older database (without `onboarding_status`)
  stops the script before any change;
* the rollback, also after a partial run, which gave back the office database exactly;
* a run by an account without SUPER, which is the RDS case.

Then the full CTS + DPS application ran on that database and every document flow was tested.

To repeat the test on a copy of the database: `MYSQL="mysql -h<host> -uroot" MYSQL_PWD=... ./test-db-script.sh`.
