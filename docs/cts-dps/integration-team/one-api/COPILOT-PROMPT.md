# Prompt for GitHub Copilot: connect the CTS covenant system to DPS (the one API)

Copy everything below the line into Copilot Chat (agent mode) opened on the CTS repository
(`api-gateway`, `auth-service`, `covenant-service`, `covenant-platform`, `shared-library`, `frontend`).

How this prompt was made: on 28 Nov 2026 the integration below was built into a copy of the CTS app as received
("Main covenent syetem without dps"), compiled, started with MySQL 8.4, auth-service, api-gateway, covenant-service
and the Vite frontend, and tested from the browser with one file of every type (results in section 9). The exact
tested changes are in [`cts-reference/cts-integration.patch`](cts-reference/cts-integration.patch). Section 10 lists
the problems found in the CTS app itself during that run.

---

You are a senior Spring Boot 3 / React 18 engineer. Integrate this CTS covenant monitoring app with DPS (the document
processing service) through DPS's one API. Read the whole prompt first, then work section by section.

## 0. Ground rules

1. **Additive only.** Every existing screen, endpoint and test keeps working. All new backend code lives in package
   `com.crisil.covenant.dps` and is switched off unless `covenant.dps.enabled=true`
   (`@ConditionalOnProperty(prefix = "covenant.dps", name = "enabled", havingValue = "true")` on every new bean,
   controller, scheduler). With the flag off the app behaves exactly as before.
2. **Server side only.** The browser calls CTS routes only. The DPS URL, the DPS token and the callback secret never
   reach the browser.
3. **House style.** `cov_` tables, JPA entities with VARCHAR(36) UUID ids, `ApiException(HttpStatus, code, message)`
   errors in the shared `ErrorResponse` envelope, `CurrentUserContext.currentUser()` for the acting user, `Clock` bean
   for time, `WebClient` clients like `config/WebClientsConfig`, Mantine + TanStack Query on the frontend.
4. **Proposals, never automatic changes.** DPS output is shown for a person to accept. Nothing is applied to a CP until
   the person presses the existing apply/disposition buttons. Never invent a `covenantMasterId`.
5. **One key per upload.** The DPS `Idempotency-Key` is created once per upload row (`cts-upload-<row id>`) and reused
   on every retry of that upload. A retry never gets a new key.
6. **Quality gates stay green:** JaCoCo (line >= 95 %, branch >= 90 %), SpotBugs 0, ESLint 0 warnings, Vitest
   thresholds, existing ITs. Write the tests in section 8.
7. If a screen this prompt names does not exist yet in your branch (the CTS UI is still being built), add the DPS
   panel to the screen that plays that role (onboarding of a CP, amendment of a CP's covenants, assessment of a CP).

## 1. The DPS contract (read this first)

Full contract: `docs/cts-dps/integration-team/one-api/README.md` in the DPS repository, with the JSON schemas
`contracts/schemas/document-request.json`, `app-result.json` and `event.json`.

- **Request:** `POST {dps}/dps/v1/documents`, `multipart/form-data`, part `file` (the document) and part `request`
  (JSON). Headers: `Authorization: Bearer <DPS service token>`, `Idempotency-Key`, `X-User` (the RM).
  `request` = `{"purpose": "ONBOARDING|AMENDMENT|ASSESSMENT", "documentType": null|"LOAN_AGREEMENT"|"SANCTION_LETTER"|
  "AMENDMENT"|"WAIVER_CONSENT"|"FINANCIAL_STATEMENT"|"COMPLIANCE_CERTIFICATE"|"STOCK_STATEMENT", "cpId": "...",
  "clientReference": "<your upload row id>", "asOfDate": "YYYY-MM-DD" (assessment), "baseCovenants": [...]
  (amendment, required), "loanCurrency": "INR" and "fxRates": {"USD": 83.5} (financial statements)}`. Unknown fields
  are refused (400). **DPS asks CTS nothing**: whatever it needs comes in this one request.
- **Answer:** `202` (new job) or `200` (same request again, or the same file already read for this CP):
  `{"jobId", "documentVersionId", "status", "duplicate", "clientReference"}`.
- **Errors:** 400 (`VALIDATION_FAILED`, `INVALID_INPUT`, `BASE_REQUIRED`, `UNSUPPORTED_FORMAT`, `EMPTY_FILE`),
  401/403 (token, network, tenant), 409 (`IDEMPOTENCY_KEY_REUSED`: a bug in key generation), 413 (`FILE_TOO_LARGE`),
  422 (`FILE_REFUSED`, `details.reason` = `TYPE_SPOOFED` / `MACRO_PRESENT`), 429 / 503 with `Retry-After`
  (send again later with the SAME key). A network error or timeout = unknown outcome: send again with the same key.
- **Callback:** DPS posts `{"events": [...]}` to one CTS endpoint, signed:
  `X-DPS-Signature: sha256=<hex HMAC-SHA256 of the exact body bytes with the shared secret>`. At least once, in order;
  any non-2xx makes DPS resend the same batch. Final events: `dps.extraction.completed` and
  `dps.extraction.needs_review` (both carry `payload.result`, the output), `dps.job.failed` / `dps.job.dead` /
  `dps.job.cancelled` (carry `payload.errorCode`, `payload.message`), `dps.extraction.shadow` (DPS in shadow mode:
  no result). Every event carries `jobId` and `payload.clientReference`.
- **Output (`payload.result`, schema `app-result.json`):** `status` (`DONE` | `NEEDS_REVIEW`), `documentProfile`,
  `covenants[]`, `scheduleTerms[]`, `agreementTerms[]`, `amendmentChanges[]` + `effectiveDate`, `figures[]`,
  `certificateStatuses[]`, `stockStatement`, `warnings[]`. Every item has `fieldId`, `confidence`, `needsReview` and
  `evidence {page, quote, sheet, cell}`. Decide on `result.status` and each item's `needsReview`, never on the event
  type. A value DPS could not read is `null`.

## 2. Configuration

Add `DpsProperties` (`@ConfigurationProperties(prefix = "covenant.dps")`): `enabled` (default false), `baseUrl`,
`token`, `callbackSecret`, `maxFileMb` (default 50). Values from environment / vault, never in the repo:

```yaml
covenant:
  dps:
    enabled: ${COVENANT_DPS_ENABLED:false}
    base-url: ${COVENANT_DPS_BASE_URL:}
    token: ${COVENANT_DPS_TOKEN:}
    callback-secret: ${COVENANT_DPS_CALLBACK_SECRET:}
    max-file-mb: 50
spring:
  servlet:
    multipart:
      max-file-size: 50MB      # Spring's default is 1 MB: every larger upload fails without this (issue C6)
      max-request-size: 55MB
```

`DpsConfig` (`@Configuration @EnableScheduling @EnableConfigurationProperties(DpsProperties.class)`, conditional):
bean `dpsWebClient` = `builder.baseUrl(baseUrl).defaultHeader(AUTHORIZATION, "Bearer " + token)` with
`codecs(c -> c.defaultCodecs().maxInMemorySize((maxFileMb + 2) MB))`.

**Required change to an existing bean** (issue C5): in `WebClientsConfig.fileUploadWebClient` add
`.codecs(c -> c.defaultCodecs().maxInMemorySize(64 * 1024 * 1024))`. `FileUploadClient.download()` buffers the
whole file and the 256 KB default makes it fail for any document larger than 256 KB (found with a 341 KB sanction
letter; it also breaks today's evidence downloads).

## 3. Database (Flyway-style migration, next free version; tested as V14)

```sql
CREATE TABLE cov_dps_submission (
    id VARCHAR(36) NOT NULL, cp_id VARCHAR(64) NOT NULL, purpose VARCHAR(16) NOT NULL,
    document_type VARCHAR(32), file_id VARCHAR(128) NOT NULL, file_name VARCHAR(255) NOT NULL,
    content_type VARCHAR(128), request_json LONGTEXT NOT NULL, idempotency_key VARCHAR(128) NOT NULL,
    state VARCHAR(16) NOT NULL, dps_job_id VARCHAR(36), dps_version_id VARCHAR(64), attempts INT NOT NULL,
    next_attempt_date DATETIME(6), last_error VARCHAR(500), result_json LONGTEXT,
    created_by VARCHAR(50) NOT NULL, created_date DATETIME(6) NOT NULL, modified_date DATETIME(6) NOT NULL,
    CONSTRAINT pk_cov_dps_submission PRIMARY KEY (id),
    CONSTRAINT uk_cov_dps_submission_key UNIQUE (idempotency_key)
) DEFAULT CHARSET=utf8mb4;
CREATE INDEX ix_cov_dps_submission_cp ON cov_dps_submission (cp_id, created_date);
CREATE INDEX ix_cov_dps_submission_job ON cov_dps_submission (dps_job_id);
CREATE INDEX ix_cov_dps_submission_due ON cov_dps_submission (state, next_attempt_date);

CREATE TABLE cov_dps_event (
    event_id VARCHAR(36) NOT NULL, seq BIGINT NOT NULL, type VARCHAR(64) NOT NULL, job_id VARCHAR(36),
    client_reference VARCHAR(128), body_json LONGTEXT NOT NULL, processed BIT NOT NULL,
    created_date DATETIME(6) NOT NULL,
    CONSTRAINT pk_cov_dps_event PRIMARY KEY (event_id)
) DEFAULT CHARSET=utf8mb4;
CREATE INDEX ix_cov_dps_event_todo ON cov_dps_event (processed, seq);
```

`DEFAULT CHARSET=utf8mb4` matters: results contain symbols such as the rupee sign. On SQL Server use
`VARCHAR(MAX)` / `NVARCHAR(MAX)` for the LONGTEXT columns.

Submission `state`: `pending` (saved, not yet accepted by DPS) -> `sent` (DPS accepted, reading) -> `done` |
`needs_review` (result arrived) | `failed` (DPS could not read it; `last_error` says why) | `rejected` (DPS refused
the file or request; no retry helps).

## 4. Backend pieces (all in `com.crisil.covenant.dps`, all conditional on the flag)

Reference implementation, compiled and run against this app: `cts-reference/cts-integration.patch`. Reimplement
in your style or apply it; keep the behaviour below.

1. **Entities + repositories:** `DpsSubmission` (annotate `@DynamicUpdate`: the sender and the callback processor
   write different columns of the same row) and `DpsEvent`; `DpsSubmissionRepository` with
   `findByCpIdOrderByCreatedDateDesc`, `findByDpsJobId`, `findDueIds(now, page)` (state `pending` and
   `next_attempt_date <= now`, oldest first), and three **guarded update queries** used by the sender:
   - `claim(id, now, until)`: `set next_attempt_date = :until where id = :id and state = 'pending' and
     next_attempt_date <= :now` (only one instance sends a row; a crashed sender's row comes back after `until`);
   - `markSent(id, job, version, now)`: always store the job id; move the state to `sent` **only if it is still
     `pending`** (`case when state = 'pending' then 'sent' else state end`): a fast DPS callback may already have
     set `done`, and a stale write must not undo it;
   - `markRetry(id, error, next, now)` and `markRejected(id, error, now)`, both `where state = 'pending'`.
2. **`DpsClient.submit(idempotencyKey, actingUser, fileName, contentType, bytes, requestJson)`:** multipart with part
   `file` (a `ByteArrayResource` overriding `getFilename()`) and part `request` (`application/json`), headers
   `Idempotency-Key` and `X-User`, 90 s timeout. A `WebClientResponseException` becomes `DpsClient.Rejected(status,
   body, Retry-After)` with `retryable()` = 429 or 5xx.
3. **`DpsSubmissionService.create(cpId, purpose, documentType, asOfDate, fileName, contentType, bytes, user)`:**
   - validate `purpose` and that `documentType` fits it (ONBOARDING: LOAN_AGREEMENT, SANCTION_LETTER;
     AMENDMENT: AMENDMENT, WAIVER_CONSENT; ASSESSMENT: FINANCIAL_STATEMENT, COMPLIANCE_CERTIFICATE,
     STOCK_STATEMENT; null always allowed), non-empty file, size <= `maxFileMb`;
   - for AMENDMENT build `baseCovenants` **on the server** from the CP's ACTIVE applied covenants
     (`AppliedCovenantRepository.findByCpIdOrderByIdAsc`): `appliedCovenantId` = applied id, `name` = master name,
     `expression` = per-CP condition else master condition (only when <= 2000 chars), `category` = master category.
     No active covenants -> 409 `NO_ACTIVE_COVENANTS` ("Onboard it first");
   - for a FINANCIAL_STATEMENT set `loanCurrency` from the CP's loan currency and `fxRates` from CTS's FX rates
     (every rate to the loan currency CTS has for the period end); DPS converts with them and holds a statement in a
     currency with no rate (`CURRENCY_DIFFERS`);
   - store the bytes with the existing `FileUploadClient.upload` (502 `FILE_UPLOAD_FAILED` on failure);
   - save a `pending` row whose `request_json` holds the DPS request (`clientReference` = the row id).
4. **`DpsDispatcher`** (`@Scheduled(fixedDelayString = "${covenant.dps.dispatch-delay-ms:3000}")`): for each due id,
   `claim` it in its own transaction, download the bytes with `FileUploadClient.download(fileId)`, call
   `DpsClient.submit`, then `markSent`. On `Rejected.retryable()` or any other exception: `markRetry` with
   `Retry-After` seconds when given, else back-off 30 s, 2 min, 10 min, 1 h. On any other 4xx: `markRejected`.
   Never hold a DB transaction open during the HTTP call.
5. **`DpsCallbackController`** `POST /api/v1/dps/callbacks` (`consumes = application/json`, body as `byte[]`):
   verify `X-DPS-Signature` with `DpsSignature.valid(body, header, secret)` (HMAC-SHA256, constant-time compare);
   invalid -> 401. Store each event once by `eventId` (skip known ids), answer 202. No business work here.
6. **`DpsEventProcessor`** (`@Scheduled(fixedDelayString = "${covenant.dps.process-delay-ms:2000}")`,
   `@Transactional`): unprocessed events in `seq` order, 100 at a time. For each event, update **every** submission
   with that `dps_job_id` plus the one whose id = `payload.clientReference` (the same file sent twice gets one DPS
   job): completed/needs_review -> `done` if `result.status == "DONE"` else `needs_review`, store `result` JSON
   (`result` is always there in full); shadow -> `failed`
   "DPS is in shadow mode: no result"; failed/dead/cancelled -> `failed` with `errorCode: message`. Other types:
   ignore. A bad event is logged and marked processed so it never blocks the queue.
7. **`DpsDocumentController`** under `/api/v1/credit-proposals/{cpId}/dps-documents`:
   `POST` (multipart `file`, `purpose`, optional `documentType`, optional `asOfDate` ISO date) -> 202 with the view;
   `GET` (list, newest first); `GET /{submissionId}` (404 unless it belongs to that CP). View:
   `{id, cpId, purpose, documentType, fileName, state, dpsJobId, error, uploadedBy, uploadedAt, updatedAt, result}`.
   Apply the same CP access check as the rest of the CP screens before every call (see issue C8).
8. **DPS never calls CTS except the callback.** It does not read your covenant library, validate formulas or look up
   master data. CTS does that itself: match each DPS covenant to a library master (name, metric, `referencedMeasures`),
   map DPS's measure code in `expression` (`NET_LEVERAGE_RATIO <= 3.75`) to your own (`NET_LEVERAGE`) and validate it
   with your formula engine before it is applied; match the identifiers in `documentProfile` (all reported with match
   status `NONE`) to your master data.

## 5. Network and security

- DPS -> CTS: only the callback, to the **internal covenant-service URL**, not the user-facing gateway;
  allow only the DPS address range; the callback is authenticated by its signature.
- CTS -> DPS: HTTPS in the target environment, service token from the vault.
- DPS settings Ops must set: `DPS_AUTH_MODE=SERVICE_TOKEN`, `DPS_SERVICE_TOKEN_SHA256`, `DPS_SERVICE_ALLOWED_NETWORKS`,
  `DPS_CORE_BASE_URL` (covenant-service internal URL), `DPS_EVENTS_PUSH_PATH=/api/v1/dps/callbacks`,
  `DPS_EVENTS_PUSH_SECRET` (= `covenant.dps.callback-secret`), `DPS_ROLLOUT_DEFAULT=ASSISTED` for the pilot
  (`SHADOW` returns no result to CTS).

## 6. Frontend

1. `src/api/dps.ts`: types for the output (above) and `dpsApi.list(cpId)`, `dpsApi.upload(cpId, purpose, file,
   documentType?, asOfDate?)` (FormData, through the existing `apiFetch`).
2. `src/pages/dps/DpsDocumentPanel.tsx`, one reusable panel `({cpId, purpose, title, onUseCovenant?})`:
   - file input (`.pdf,.docx,.xlsx,.xls,.csv,.png,.jpg,.jpeg`), type select for the purpose ("Let DPS decide" = no
     type), period end (ASSESSMENT only), "Upload to DPS";
   - list of this CP's uploads for the purpose with a state badge (Queued, Processing, Read, Read - please check,
     Refused, Failed) and the error text;
   - poll `GET` every 5 s **only while** some upload is `pending` or `sent` (`refetchInterval` returning false
     otherwise);
   - the result of the selected upload: document profile line; covenants table (name + `possible` badge, condition,
     frequency/cron, evidence page + quote + `readBy` (rules, AI, both), check/ok badge, action button); changes table
     (covenant `name`, "applied <id>" or "not a covenant of this CP", change + `description`, from, to, effective
     date, evidence); certificate table (covenant, figure, declared badge); stock statement table; figures table;
     schedule and agreement terms line; warning count and codes.
   - a "To check" list of the `AI_DISMISSED` warnings (each message names the page and why the Document Agent said
     the sentences there are not covenants). They are **not** covenants and are never added to the grid; the person
     opens the page and, if one is a covenant, adds it with "Add custom covenant".
3. Place it:
   - **Onboarding wizard** (`CpOnboardingWizard.tsx`, the "Review & configure" step, above the grid), purpose
     ONBOARDING, with `onUseCovenant`:
     - the action opens a picker of CTS library covenants, filtered by the DPS covenant's name and metric (CTS does the
       matching; DPS sends no library id). The person picks one, or "none fits";
     - picked and the master is **already applied** to the CP (row `alreadyApplied` or in `appliedMasterIds`):
       change nothing; show "<name> is already applied to this CP. The document reads "<expression>". To change the
       applied covenant, upload the document as an amendment on the CP page." (A second apply would collide.)
     - picked, not applied: add the master with the existing `addFromLibrary` (fetch it with `covenantsApi.getOne`) if
       missing, then set the row's `conditionOverride` (FINANCIAL only: DPS's condition with your measure code,
       validated by your formula engine), frequency, cron (CUSTOM), start date; show "added to the grid from the
       document. Review it before applying." Do not select it automatically and do not change other rows.
     - "none fits": open the existing "Add custom covenant" modal **prefilled** (pass an `initial` prop): name,
       definition = expression (AUTO when FINANCIAL with an expression, else MANUAL with the text), frequency/cron,
       start date. The person edits and saves through the existing custom-covenant route, whose formula validation
       applies.
     - `possible: true` items: show them, never preselected.
   - **CP detail page** (`CpDetailPage.tsx`), purpose AMENDMENT. Show the panel **whether or not** the monitoring list
     shows covenants for the signed-in user (that list is scoped by RM ownership; the backend already refuses a CP
     with no active covenants). Approving a change goes through the existing applied-covenant update / suspend /
     disposition paths.
   - **CP assessment page** (`CpAssessmentPage.tsx`, below the compliance certificate panel), purpose ASSESSMENT.
4. Threshold provenance for an accepted DPS condition: `USER` (a person confirmed it). Do not label DPS rows `ML`.

## 7. Using the assessment outputs

- `figures[]` (statements, stock statements): after a person confirms them, write them to a CTS-owned key-value
  table (e.g. `cov_dps_figure (cp_id, as_of_date, code, value, unit, submission_id)`) registered once as a KEY_VALUE
  data source (entity key CP_ID, as-of `as_of_date`, code `code`, value `value`) with measures mapped to the codes;
  the assessment engine then reads them unchanged. Keep `unit` (e.g. `INR_LAKH`, `GBP_MN`, `PERCENT`) and never mix
  units for one measure.
- `certificateStatuses[]`: show next to the matching applied covenant (by measure code or name; unmatched rows shown
  apart); a chosen status is recorded through the existing disposition path with status source `AI`.
- `stockStatement`: stock by type, receivables up to / over 90 days, creditors, margins, drawing power, sanctioned
  limit, outstanding, shortfall (as printed; `units` says lakh / crore). DPS's own warnings say when the printed
  figures do not add up (`TOTALS_DO_NOT_ADD`, `DP_MISMATCH`, `SHORTFALL_MISMATCH`).

## 8. Tests to write

- `DpsClient` (MockWebServer): 202, 200 duplicate, 409, 413, 422, 429 with Retry-After, timeout.
- `DpsSignature`: valid, changed body, missing header, empty secret.
- `DpsDispatcher`: same key on every retry; `rejected` on a non-retryable 4xx; back-off; a callback that arrives
  before `markSent` keeps its `done` state; two instances never send one row twice.
- `DpsCallbackController`: duplicate event ids stored once, bad signature 401, unsigned 401.
- `DpsEventProcessor`: each event type; two submissions on one job both finish; a broken event does not block.
- `DpsSubmissionService`: purpose/type validation, empty / too large file, amendment with and without active
  covenants, baseCovenants content.
- `DpsDocumentController`: ownership denied, wrong CP for a submission id (404).
- Frontend (Vitest): upload calls the API; polling stops when nothing is pending; a picked master already applied
  shows the message and changes no row; a picked master not applied adds an unselected row with the override; "none
  fits" opens the prefilled modal; `possible` badge shown.
- Dev: a WireMock stub for `POST /dps/v1/documents` (202 body from the README) and a test helper that posts a
  signed callback, so the dev profile runs without DPS.

## 9. What the reference integration returned (28 Nov 2026, from the browser)

| Screen | File | DPS result in CTS |
|---|---|---|
| Onboarding CP-1001 | agreement PDF (ADB loan) | LOAN_AGREEMENT, 28 covenants, 6 schedule terms |
| Onboarding CP-1001/1005 | agreement DOCX | 5 covenants (`DSCR >= 1.25`, `DEBT_TO_EBITDA <= 3.5`, `CURRENT_RATIO >= 1.2` ...), 2 matched to the CTS library |
| Onboarding CP-1002 | sanction letter PDF (341 KB) | SANCTION_LETTER, 7 covenants, 9 agreement terms, 6 schedule terms |
| CP detail CP-1003/1004 | waiver letter PDF | 4 changes with name and description (waived sections 5.01(a), 6.09, 6.10, 6.12; none is a covenant of these CPs) |
| Assessment CP-1004 | compliance certificate PDF and photo (PNG) | 3 certified figures each (DSCR 2.22, PADSCR 1.98, LLCR 9.05) |
| Assessment CP-1004 | financial statement PDF | FINANCIAL_STATEMENT, figures with unit and period |
| Assessment CP-1004 | stock statement CSV and XLSX (XLSX with "Let DPS decide") | STOCK_STATEMENT, all 14 amounts exact (drawing power 405, shortfall 20) |
| Onboarding CP-1003 (29 Nov 2026) | agreement PDF, 34 MB, 281 pages | uploaded from the screen in 90 s after C15 was changed in the test copy; DPS read it (LOAN_AGREEMENT) |
| DPS one API directly | 75 MB amendment (529 pages) | `413 FILE_TOO_LARGE` "The file is larger than 50 MB." (the limit; CTS shows the message) |

## 10. Problems found in the CTS app itself (please review; fix what you agree with)

These were found while running the app as received on MySQL 8.4. **C5, C6 and C8 block the DPS integration**; the
others block a clean deployment or are risks. Each item says what was seen and a suggested fix. Report back which
ones you fix and which ones are already handled in your environment.

| # | Problem | What we saw | Suggested fix |
|---|---|---|---|
| C1 | Migrations do not match the JPA entities | With `ddl-auto: validate` covenant-service stops: `missing table [cov_applied_covenant]`, then `missing column [effective_date]` (also `maturity_date`); the entity maps the status field to column `onboarding_status`, the migration creates `status`; the entity joins `covenant_id`, the migration creates `covenant_master_id` (so applied covenants had no master); auth-service: `missing table [audit_log]`, `wrong column type ... [id] in table [password_history]` | Generate the schema from the entities once (`ddl-auto: create` on an empty DB, or `hibernate.hbm2ddl` script export), diff with the migrations, add one migration that brings the DB to the entity model; keep `validate` |
| C2 | MySQL row size | `V1__baseline.sql` fails on MySQL with `ERROR 1118 Row size too large` under the default `utf8mb4` (several large VARCHAR columns in one table) | Make the large free-text columns `TEXT`/`LONGTEXT` (and the entities `@Lob` or `columnDefinition`), or reduce their lengths |
| C3 | Scripts are SQL Server dialect, the app runs MySQL | `VARBINARY(MAX)` (Quartz tables), `VARCHAR(MAX)` in scripts; no Flyway dependency in the build, so nothing applies them automatically | Add Flyway (or document the exact manual order) and keep one dialect per target DB (`db/migration/mysql`, `db/migration/sqlserver`) |
| C4 | Table name case | `V13` creates `COV_BORROWER_CP_DATA` (upper case); Spring's naming strategy reads `cov_borrower_cp_data`; on MySQL on Linux (case-sensitive, e.g. AWS RDS) the onboarding grid is always empty | Create the table in lower case (the convention everywhere else) |
| C5 | File download limited to 256 KB | `FileUploadClient.download()` fails with `DataBufferLimitException` for any file > 256 KB (WebClient default buffer); breaks evidence downloads today and the DPS dispatcher | `fileUploadWebClient`: `.codecs(c -> c.defaultCodecs().maxInMemorySize(64 MB))` |
| C6 | Upload limited to 1 MB | no `spring.servlet.multipart.*` settings: Spring's default 1 MB applies to every multipart upload (evidence, certificates, DPS) | `max-file-size: 50MB`, `max-request-size: 55MB` |
| C7 | Unknown routes answer 500 | `GET /api/v1/no-such-route` (not a route) -> `500 INTERNAL_ERROR` "An unexpected error occurred" (`NoResourceFoundException` handled as a generic error) | Map `NoResourceFoundException` / `NoHandlerFoundException` to 404 in `GlobalExceptionHandler` |
| C8 | Gateway does not enforce login; identity comes from a client header | every `/api/v1/**` route is `permitAll` in the gateway; `GET /api/v1/credit-proposals/CP-1001/dps-documents` through the gateway without a token -> 200; covenant-service trusts `X-User` from the request | Require a valid access token on `/api/v1/**` (except login/refresh), drop any client `X-User` and set it from the verified token in the gateway; keep the DPS callback on the internal covenant-service URL only |
| C9 | Two services do not build as runnable jars | `api-gateway` and `auth-service` jars (20 KB / 153 KB) start with "no main manifest attribute": the parent POM declares `spring-boot-maven-plugin` only in `pluginManagement` | Add the plugin to each service's `<build><plugins>` (or run `spring-boot:repackage`) |
| C10 | Build scripts point to a missing folder | `build.bat` / `start.bat` use `backend\`; the repo has `covenant-service`, `auth-service`, `api-gateway` | Update the scripts |
| C11 | Actuator health DOWN | `GET /actuator/health` of covenant-service = `{"status":"DOWN"}` while the API works (a dependency health check fails in dev) | Find the failing indicator (`management.endpoint.health.show-details`), fix or exclude it, so load balancers do not drop the service |
| C12 | Seed scripts | demo `V23__extension_waiver_demo_data.sql` has a MySQL syntax error (line 89); auth `V8`/`V9` add columns `V1` already creates (`Duplicate column`) | Fix the scripts so a fresh install runs clean |
| C13 | Recommendations depend on C1 | "Recommendations unavailable" on CP-1001/1002 until C1 was patched by hand; after that the wizard loaded 42 recommendations | Comes with C1 |
| C14 | CP detail page hides data for non-owners | the monitoring list (`/monitoring/cps/{cpId}/covenants`) is scoped by RM ownership and shows "No covenants applied to this CP yet" to other users although the CP has 4 active covenants | Confirm this is intended; if yes, say "no covenants you own" instead |
| C15 | Large uploads fail after 10 s, and are sent three times | a 34 MB agreement uploaded from the onboarding screen: `FILE_UPLOAD_FAILED` "The file could not be stored." after 34 s (gateway 502); log: `TimeoutException: Did not observe any item or terminal signal within 10000ms` in `WebClientFileUploadClient`. `resilience4j.timelimiter.instances.fileUpload.timeout-duration: 10s` cuts the upload, and `retry.instances.fileUpload.max-attempts: 3` sends the whole file again each time. With 120 s and one attempt the same upload took 90 s and worked | Size the upload time limit to the largest file (50 MB): e.g. `timeout-duration: 120s`; do not retry an upload that may already be stored (`max-attempts: 1`, or retry only on connect errors); show "uploading" in the UI while it runs |

## 11. Done when

- With `covenant.dps.enabled=false` nothing changes (all existing tests pass).
- With it on, an RM uploads one file of each type from the three screens, sees "Processing", then the result with
  evidence; onboarding can add matched covenants to the grid and prefill custom covenants; nothing is applied until
  "Confirm and apply".
- DPS down: uploads stay `pending` and go through once DPS is back, with the same idempotency key.
- A 1 MB+ and a 256 KB+ file both work (C5, C6).
- All quality gates pass; section 10 items are fixed or answered.
