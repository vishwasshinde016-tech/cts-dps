#!/usr/bin/env bash
# Tests cts-db-update.sql and cts-db-rollback.sql on a CTS database cov_monitoring (the office dump, or the
# schema fixture in CI). It changes the database and leaves it UPDATED (the state the app runs on).
#
#   MYSQL="mysql -h127.0.0.1 -P3306 -uroot" MYSQL_PWD=... ./test-db-script.sh
#   MYSQL="docker exec -i -e MYSQL_PWD=... cts-office-mysql mysql -uroot" ./test-db-script.sh
#
# Needs a root (SUPER) account: it also proves what an account WITHOUT SUPER gets on a server with binary logging.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
DB="$HERE/../db"  # DPS repo: cts-integration/test + cts-integration/db
[ -f "$HERE/cts-db-update.sql" ] && DB="$HERE"  # CTS repo: database/ holds the script and the SQL together
MYSQL="${MYSQL:-mysql -h127.0.0.1 -uroot}"
PW="dps-app-test-$(date +%s)-pw"   # a throwaway password for the test account only
fails=0

q()    { $MYSQL --database=cov_monitoring "$@" 2>&1 | grep -v "Using a password"; }
qn()   { q -N -B "$@"; }
ok()   { echo "  PASS  $1"; }
bad()  { echo "  FAIL  $1"; fails=$((fails + 1)); }
same() { if [ "$1" = "$2" ]; then ok "$3"; else bad "$3"; fi; }
run()  { sed "s/REPLACE_WITH_THE_DPS_APP_PASSWORD_FROM_THE_VAULT/$PW/" "$DB/cts-db-update.sql" | q "$@"; }
# The whole structure plus the data of every table the scripts touch: equal snapshots = an unchanged database.
snap() {
  qn -e "SELECT table_name, column_name, column_type, is_nullable, IFNULL(column_default, ''), collation_name
           FROM information_schema.columns WHERE table_schema = 'cov_monitoring' ORDER BY 1, 2;
         SELECT table_name, index_name, column_name, seq_in_index, non_unique FROM information_schema.statistics
          WHERE table_schema = 'cov_monitoring' ORDER BY 1, 2, 4;
         SELECT constraint_name, table_name FROM information_schema.table_constraints
          WHERE constraint_schema = 'cov_monitoring' ORDER BY 1, 2;
         SELECT trigger_name FROM information_schema.triggers WHERE trigger_schema = 'cov_monitoring' ORDER BY 1;
         SELECT COUNT(*) FROM mysql.user WHERE user = 'dps_app';
         SELECT id, name, active FROM cov_data_source ORDER BY id;
         SELECT id, data_source_id, name, active FROM cov_data_source_table ORDER BY id;
         CHECKSUM TABLE cov_applied_covenant, cov_covenant_master, cov_credit_proposal_cache, cov_document_upload,
                        cov_staging_value, cov_ops_audit EXTENDED;" | md5sum
}

echo "== 1. Before: the office database"
[ "$(qn -e "SELECT DATABASE()")" = "cov_monitoring" ] || { echo "cannot reach cov_monitoring"; exit 2; }
[ "$(qn -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='cov_monitoring' AND table_name LIKE 'dps%'")" = "0" ] \
  || { echo "cov_monitoring already has dps tables: run cts-db-rollback.sql first"; exit 2; }
OFFICE="$(snap)"
qn -e "SELECT CONCAT('  binary logging=', @@log_bin, ', log_bin_trust_function_creators=', @@log_bin_trust_function_creators,
                     ', lower_case_table_names=', @@lower_case_table_names, ', MySQL ', @@version)"

echo "== 2. The password line not changed: stops before any change"
out="$(q < "$DB/cts-db-update.sql")"
echo "$out" | grep -q "ERROR 1242" && ok "stopped with ERROR 1242" || bad "did not stop: $out"
same "$(snap)" "$OFFICE" "database unchanged"

echo "== 3. A DBA account without SUPER on a server with binary logging"
qn -e "DROP USER IF EXISTS 'dps_dba_test'@'%'; CREATE USER 'dps_dba_test'@'%' IDENTIFIED BY '$PW';
       GRANT ALTER, CREATE, INDEX, REFERENCES, INSERT, UPDATE, DELETE, SELECT, DROP, TRIGGER ON cov_monitoring.* TO 'dps_dba_test'@'%';
       GRANT CREATE USER ON *.* TO 'dps_dba_test'@'%'; GRANT SELECT ON mysql.user TO 'dps_dba_test'@'%';
       GRANT SELECT, INSERT, UPDATE, DELETE ON cov_monitoring.* TO 'dps_dba_test'@'%' WITH GRANT OPTION;" >/dev/null
NOSUPER="$(echo "$MYSQL" | sed -E "s/-u ?[^ ]+/-udps_dba_test -p$PW/")"
if [ "$(qn -e "SELECT @@log_bin_trust_function_creators")" = "1" ] || [ "$(qn -e "SELECT @@log_bin")" = "0" ]; then
  out="$(sed "s/REPLACE_WITH_THE_DPS_APP_PASSWORD_FROM_THE_VAULT/$PW/" "$DB/cts-db-update.sql" | $NOSUPER --database=cov_monitoring 2>&1)"
  echo "$out" | grep -q "ERROR" && bad "without SUPER (triggers allowed here): $(echo "$out" | grep ERROR)" \
                               || ok "without SUPER: runs (this server allows triggers without SUPER)"
  out="$(q < "$DB/cts-db-rollback.sql")"; echo "$out" | grep -q ERROR && bad "rollback: $out"
  same "$(snap)" "$OFFICE" "rollback: database exactly as before"
else
  out="$(sed "s/REPLACE_WITH_THE_DPS_APP_PASSWORD_FROM_THE_VAULT/$PW/" "$DB/cts-db-update.sql" | $NOSUPER --database=cov_monitoring 2>&1)"
  err="$(echo "$out" | grep -m1 ERROR)"
  echo "$err" | grep -qiE "SUPER|log_bin_trust_function_creators" && ok "without SUPER: stops at the first trigger ($err)" \
                                                                   || bad "without SUPER: unexpected: ${err:-no error}"
  echo "   -> partial install; the rollback must remove it"
  out="$(q < "$DB/cts-db-rollback.sql")"; echo "$out" | grep -q ERROR && bad "rollback after a partial run: $out"
  same "$(snap)" "$OFFICE" "rollback after a partial run: database exactly as before"
fi
qn -e "DROP USER IF EXISTS 'dps_dba_test'@'%'" >/dev/null

echo "== 4. An older CTS database (cov_applied_covenant without onboarding_status) stops before any change"
# the office's CHECK rule ck_applied_status uses the column: MySQL renames it only without the rule (put back after)
CK="CONSTRAINT ck_applied_status CHECK ((onboarding_status in ('active','suspended','expired')))"
out="$(q -e "ALTER TABLE cov_applied_covenant DROP CHECK ck_applied_status, RENAME COLUMN onboarding_status TO status_old")"
[ -z "$out" ] || bad "could not make the older database: $out"
out="$(run)"
echo "$out" | grep -q "ERROR 1242" && ok "older database: stopped with ERROR 1242" || bad "older database did not stop: $out"
out="$(q -e "ALTER TABLE cov_applied_covenant RENAME COLUMN status_old TO onboarding_status, ADD $CK")"
[ -z "$out" ] || bad "could not restore the office table: $out"
same "$(snap)" "$OFFICE" "older database: unchanged"

echo "== 4b. The real run (root)"
APPLIED="$(qn -e "SHOW CREATE TABLE cov_applied_covenant; CHECKSUM TABLE cov_applied_covenant;")"
out="$(run)"
echo "$out" | grep -q ERROR && bad "update failed: $(echo "$out" | grep ERROR)" || ok "update ran without an error"
echo "$out" | grep -A1 -E "expect" | sed 's/^/     /'
[ "$(qn -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='cov_monitoring' AND table_name LIKE 'dps\_%'")" = "7" ] \
  && ok "7 dps tables" || bad "dps table count"
same "$(qn -e "SHOW CREATE TABLE cov_applied_covenant; CHECKSUM TABLE cov_applied_covenant;")" "$APPLIED" \
  "cov_applied_covenant untouched (structure and data)"
UPDATED="$(snap)"

echo "== 5. A second run stops before any change"
out="$(run)"
echo "$out" | grep -q "ERROR 1242" && ok "stopped with ERROR 1242" || bad "second run did not stop: $out"
same "$(snap)" "$UPDATED" "database unchanged by the second run"

echo "== 6. What dps_app may and may not do"
APP="$(echo "$MYSQL" | sed -E "s/-u ?[^ ]+/-udps_app -p$PW/")"
as_app() { $APP --database=cov_monitoring -N -B -e "$1" 2>&1 | grep -v "Using a password"; }
allowed() { out="$(as_app "$1")"; echo "$out" | grep -q ERROR && bad "dps_app may: $2 ($out)" || ok "dps_app may: $2"; }
denied()  { out="$(as_app "$1")"
            if echo "$out" | grep -q "ERROR 1045"; then bad "dps_app may not: $2 (dps_app cannot even log in)"
            elif echo "$out" | grep -q "ERROR"; then ok "dps_app may not: $2"; else bad "dps_app may not: $2 (it could)"; fi; }
allowed "SELECT COUNT(*) FROM cov_applied_covenant" "read the applied covenants"
allowed "SELECT COUNT(*) FROM cov_covenant_master" "read the covenant library"
allowed "SELECT COUNT(*) FROM cov_credit_proposal_cache" "read the CP cache"
allowed "SELECT COUNT(*) FROM dps_job; SELECT COUNT(*) FROM cov_document_upload; SELECT COUNT(*) FROM cov_staging_value" "read its tables"
allowed "START TRANSACTION; INSERT INTO cov_ops_audit (id, action, target_type, performed_by, outcome, performed_at)
         VALUES ('dps-test-audit-row', 'TEST', 'TEST', 'test', 'success', UTC_TIMESTAMP()); ROLLBACK" "insert audit rows"
denied  "UPDATE cov_ops_audit SET detail = detail LIMIT 1" "change audit rows"
denied  "DELETE FROM cov_ops_audit LIMIT 1" "delete audit rows"
denied  "UPDATE cov_covenant_master SET name = name LIMIT 1" "change the covenant library"
denied  "UPDATE cov_applied_covenant SET status = status LIMIT 1" "change applied covenants"
denied  "SELECT COUNT(*) FROM cov_assessment_cycle" "read other CTS tables"
denied  "SELECT COUNT(*) FROM cov_users.users" "read the user database"
denied  "CREATE TABLE dps_extra (id INT)" "create tables"
denied  "DROP TABLE dps_job" "drop tables"

echo "== 7. Triggers"
# A test row inside a transaction: the trigger's error ends the session, so the row is rolled back (never kept).
AUDIT_ROW="INSERT INTO cov_ops_audit (id, action, target_type, performed_by, outcome, performed_at)
  VALUES ('dps-trigger-test', 'TEST', 'test', 'dba-test', 'success', UTC_TIMESTAMP())"
REVIEW_ROW="INSERT INTO dps_review_decision (id, job_id, run_no, field_id, reviewer, action, sampled, at)
  VALUES ('dps-trigger-test', 'j', 1, 'f', 'dba-test', 'ACCEPT', 0, UTC_TIMESTAMP(6))"
for t in cov_ops_audit dps_review_decision; do
  row="$AUDIT_ROW"; [ "$t" = dps_review_decision ] && row="$REVIEW_ROW"
  for change in "UPDATE $t SET id = id WHERE id = 'dps-trigger-test'" "DELETE FROM $t WHERE id = 'dps-trigger-test'"; do
    out="$(q -e "START TRANSACTION; $row; $change; COMMIT;")"
    echo "$out" | grep -q "append-only" && ok "$t: ${change%% *} refused, even for root" || bad "$t ${change%% *}: $out"
  done
  same "$(qn -e "SELECT COUNT(*) FROM $t WHERE id = 'dps-trigger-test'")" "0" "$t: the test row was not kept"
done

echo "== 8. Rollback refuses once DPS has processed a document"
qn -e "INSERT INTO cov_document_upload (id, cp_id, document_version_id, file_name, content_type, file_size_bytes, sha256,
         object_key, storage_path, metadata_json, receipt_timestamp, accepted, uploaded_by, uploaded_at, dps_status)
       VALUES ('dps-test-doc', 'CP-TEST', 'dps-test-doc', 't.pdf', 'application/pdf', 1, REPEAT('0', 64), 'dps/dps-test-doc',
               'dps/dps-test-doc', '{}', UTC_TIMESTAMP(), 1, 'test', UTC_TIMESTAMP(), 'DONE')" >/dev/null
before="$(snap)"
out="$(q < "$DB/cts-db-rollback.sql")"
echo "$out" | grep -q "ERROR 1242" && ok "rollback stopped" || bad "rollback did not stop: $out"
same "$(snap)" "$before" "database unchanged"
qn -e "DELETE FROM cov_document_upload WHERE id = 'dps-test-doc'" >/dev/null

echo "== 9. Rollback, then the update again"
out="$(q < "$DB/cts-db-rollback.sql")"
echo "$out" | grep -q ERROR && bad "rollback: $out" || ok "rollback ran"
same "$(snap)" "$OFFICE" "after rollback: database exactly as the office one"
out="$(run)"
echo "$out" | grep -q ERROR && bad "update again: $out" || ok "update runs again after a rollback"
same "$(snap)" "$UPDATED" "same result as the first run"

echo
if [ "$fails" = 0 ]; then echo "ALL PASSED (database left UPDATED; dps_app password is the test one: reset it)"; exit 0; fi
echo "$fails FAILED"; exit 1
