# CTS to DPS: the one API

One call in, one callback out. CTS sends a document; DPS reads it and sends the finished output once.
Everything else on DPS (jobs, review, evidence, the compatibility routes) stays available for support, but CTS
needs only this page.

```
CTS (covenant-service)                                    DPS
  |  POST /dps/v1/documents  (file + request JSON)  --->   stores the file once (SHA-256), queues one job
  |  <--- 202 {jobId, documentVersionId, ...}               workers read it (classify, extract, check)
  |                                                         ...seconds to minutes...
  |  <--- POST {CTS}/api/v1/dps/callbacks  {"events":[...]} signed, in order, retried until CTS answers 2xx
  |       final event: payload.result = the output in CTS terms (schemas/app-result.json)
```

- Contract: [`contracts/dps-jobs-api.yaml`](../../../../contracts/dps-jobs-api.yaml) (`submitDocument`),
  request [`document-request.json`](../../../../contracts/schemas/document-request.json),
  output [`app-result.json`](../../../../contracts/schemas/app-result.json),
  events [`event.json`](../../../../contracts/schemas/event.json).
- Prompt for the CTS engineer's Copilot: [COPILOT-PROMPT.md](COPILOT-PROMPT.md).
- Tested CTS-side integration (compiled and run against the CTS app as received, 28 Nov 2026):
  [cts-reference/cts-integration.patch](cts-reference/cts-integration.patch).

## 1. The request

`POST /dps/v1/documents`, `multipart/form-data`, two parts:

| Part | Content |
|---|---|
| `file` | The document: PDF, DOCX, XLSX, XLS, CSV, PNG or JPEG. Up to `DPS_MAX_UPLOAD_MB` (default 50). |
| `request` | JSON, [`document-request.json`](../../../../contracts/schemas/document-request.json). Unknown fields are refused. |

| Header | Rule |
|---|---|
| `Authorization: Bearer <token>` | The CTS service token. DPS keeps only its SHA-256 (`DPS_SERVICE_TOKEN_SHA256`) and accepts it only from `DPS_SERVICE_ALLOWED_NETWORKS`. |
| `Idempotency-Key` | Required, 8 to 128 characters, **one per user action** (for example `cts-upload-<upload row id>`). Retry with the same key and the same file and request: you get the same job back. |
| `X-User` | The RM who uploaded. Recorded for audit and used for the per-person queue cap; it never grants rights. |
| `X-Correlation-Id` | Optional; carried into every DPS log line and event. |

### What to send per CTS flow (architect Miro flows)

| CTS flow | `purpose` | `documentType` (send it when the user picked it; null lets DPS classify) | Also send |
|---|---|---|---|
| Onboarding: loan agreement / sanction letter | `ONBOARDING` | `LOAN_AGREEMENT`, `SANCTION_LETTER` or null | `cpId`, optionally `obligorId`, `facilityIds` |
| Amendment | `AMENDMENT` | `AMENDMENT`, `WAIVER_CONSENT` or null | `baseCovenants`: the CP's approved covenants (`appliedCovenantId`, `name`, `expression`). Required. |
| Assessment: financial statement | `ASSESSMENT` | `FINANCIAL_STATEMENT` | `asOfDate` (period end), `basis`, `expectedCurrency`, `expectedUnits` |
| Assessment: compliance certificate | `ASSESSMENT` | `COMPLIANCE_CERTIFICATE` | `asOfDate`, `cycleId` |
| Assessment: stock statement | `ASSESSMENT` | `STOCK_STATEMENT` | `asOfDate` (month end), `expectedUnits` if the statement may not say lakh/crore |
| Assessment: not sure which | `ASSESSMENT` | null | DPS classifies (one extra step) |

Example (onboarding):

```json
{"purpose": "ONBOARDING", "documentType": "LOAN_AGREEMENT", "cpId": "CP-1001",
 "clientReference": "cts-upload-8841"}
```

Example (amendment):

```json
{"purpose": "AMENDMENT", "cpId": "CP-1001", "clientReference": "cts-upload-8842",
 "baseCovenants": [{"appliedCovenantId": "17", "name": "Minimum DSCR", "expression": "DSCR >= 1.5",
                    "category": "FINANCIAL"}]}
```

## 2. The answer to the request

`202 Accepted` (new job) or `200 OK` (same request again, or the same document for the same CP already read):

```json
{"jobId": "5b0c...", "documentVersionId": "sha256-7ea2550e...", "status": "QUEUED", "duplicate": false,
 "clientReference": "cts-upload-8841",
 "links": {"self": "/dps/v1/jobs/5b0c...", "result": "/dps/v1/jobs/5b0c.../result"}}
```

Save `jobId` against the upload. **Correlate callbacks by `jobId`.** `clientReference` is echoed for convenience.

The same bytes for the same CP and purpose are read once: a second upload returns the first `jobId`
(`duplicate: true`). If that job already finished, DPS sends its callback again under the new `clientReference`.

### Errors (body: `{code, message, details, timestamp}`, codes in `contracts/catalogues/errors.yaml`)

| HTTP | code | What CTS does |
|---|---|---|
| 400 | `VALIDATION_FAILED` | Fix the request part (`details.fields` names the field). Do not retry as is. |
| 400 | `INVALID_INPUT` | `documentType` does not fit `purpose`. |
| 400 | `BASE_REQUIRED` | Amendment without `baseCovenants` (or `amendsVersionId`). |
| 400 | `UNSUPPORTED_FORMAT`, `EMPTY_FILE` | Tell the user. |
| 400 | `IDEMPOTENCY_KEY_REQUIRED` | Send the header. |
| 401 / 403 | `UNAUTHORIZED`, `FORBIDDEN`, `TENANT_MISMATCH` | Configuration: token, network, tenant. |
| 409 | `IDEMPOTENCY_KEY_REUSED` | The key was used for a different file or request: a bug in key generation. |
| 413 | `FILE_TOO_LARGE` | Tell the user to split the file. |
| 422 | `FILE_REFUSED` | `details.reason`: `TYPE_SPOOFED` (the content is not what the name says) or `MACRO_PRESENT`. Tell the user. |
| 429 | `QUEUE_FULL`, `USER_QUEUE_FULL` | Retry after `Retry-After` seconds with the **same** key. |
| 503 | `BUSY_RETRY` | Retry after `Retry-After` with the same key. |
| network error / timeout | - | Unknown outcome: retry with the **same** key and body. Never a new key. |

Deep checks (encrypted or damaged files, active content, too many pages) run in DPS's sandbox after the 202.
Such a file ends in a `dps.job.failed` callback whose `payload.errorCode` says why (`ENCRYPTED`, `CORRUPT`,
`UNSAFE_CONTENT`, `TOO_MANY_PAGES` ...).

## 3. The callback

DPS posts to `DPS_CORE_BASE_URL` + `DPS_EVENTS_PUSH_PATH` (for example `/api/v1/dps/callbacks`):

```
POST /api/v1/dps/callbacks
Content-Type: application/json
X-DPS-Signature: sha256=<hex HMAC-SHA256 of the exact body bytes with DPS_EVENTS_PUSH_SECRET>
Authorization: Bearer <DPS_CORE_SERVICE_TOKEN>   (if CTS's gateway asks for one)

{"events": [ {event}, {event}, ... ]}
```

Rules for the receiver:

1. Verify `X-DPS-Signature` on the raw body before parsing (constant-time compare). Refuse with 401 if it fails.
2. Store each event by `eventId` (unique). An `eventId` already stored is skipped: delivery is at least once.
3. Answer `2xx` only after the events are stored. Any other answer makes DPS send the same batch again in 30 s,
   in order; DPS never skips ahead. A `400`/`422` makes DPS send the batch one event at a time and skip only the
   event CTS still refuses (recorded on DPS as `EVENT_PUSH_REJECTED`).
4. Do the business work (fill grids, store figures) from the stored events, not inside the HTTP call.

Event types that matter to CTS (all carry `jobId`, `payload.clientReference`):

| `type` | Meaning | `payload` |
|---|---|---|
| `dps.job.accepted` | Queued | `jobType`, `priority` |
| `dps.extraction.completed` | Read; every item passed DPS's checks | `result` (the output), `resultUrl` |
| `dps.extraction.needs_review` | Read; at least one item needs a person | `result`, `resultUrl` |
| `dps.job.failed` | Could not be read (the file, or its content) | `errorCode`, `message` |
| `dps.job.dead` | Gave up after retries (infrastructure) | `errorCode`, `message`, `attempts` |
| `dps.job.cancelled` | Cancelled | `errorCode` |
| `dps.job.retry_wait`, `dps.job.moved` | Progress only (a retry, or a long document moved to the heavy pool) | |
| `dps.extraction.shadow` | Read in SHADOW rollout mode: stored on DPS for comparison, **no result for CTS** | `resultUrl` (support only) |

`completed` and `needs_review` are **both usable results**. Decide on the output, never on the event type:
`result.status` is `NEEDS_REVIEW` whenever any item has `needsReview: true` (DPS is stricter in the output than
in its own routing), and CTS's review screen shows every item and marks those. Nothing is applied automatically. If `result` is missing (it was larger than `DPS_EVENTS_PUSH_MAX_RESULT_KB`),
`GET {resultUrl}` with the service token returns the full DPS result (`dps.result/1.0`); this is rare.

## 4. The output (`payload.result`, `dps.app-result/1.0`)

Every list item has `fieldId`, `confidence` (0-1 or null), `needsReview` and `evidence` `{page, quote, sheet,
cell}`. A value DPS could not read is `null` with a warning; DPS never guesses. Blocks that do not apply to the
document are empty (`[]` or `null`).

| Block | Filled for | CTS use |
|---|---|---|
| `documentProfile` | every document | type, legibility, key pages, signature, period, identifiers (borrower, CIN, loan account, facility), currency, units, issuer, missing required fields: the architect's "structural validation" |
| `covenants[]` | agreement, sanction letter | `name`, `category`, `expression` (CTS formula language, CTS measure codes), `covenantMasterId` only when `matchStatus` is `MATCHED` (else `CANDIDATES` with `candidates[]`, or `NONE`: use the custom-covenant route), `frequency` (CTS `Frequency` enum; half-yearly is `CUSTOM` + `cron`), `startDate`; `possible: true` = a sentence DPS could not confirm as a duty, shown apart (a possible covenant the Document Agent read as a financial test comes as `FINANCIAL` with its expression, still `possible`) |
| `scheduleTerms[]` | agreement, sanction letter | testing calendar, reporting deadlines, cure windows |
| `agreementTerms[]` | sanction letter, agreement | sanctioned amount, tenor, interest rate, facility type |
| `amendmentChanges[]`, `effectiveDate` | amendment, waiver | per `appliedCovenantId`: `ADDED`, `REMOVED`, `THRESHOLD_CHANGED`, `DEFINITION_CHANGED`, `SCHEDULE_CHANGED`, `WAIVED`, with `from` / `to`, `name` and a one-line `description` |
| `figures[]` | financial statement, stock statement | `key` (CTS measure code: `EBITDA`, `TOTAL_DEBT`, `NET_WORTH` ... ), `value`, `unit`, `asOfDate`, `basis` |
| `certificateStatuses[]` | compliance certificate | `covenant`, `figure`, `declared` (`COMPLIED`, `BREACHED`, `NOT_STATED`) |
| `stockStatement` | stock statement | stock by type, receivables up to / over 90 days, creditors, margins, drawing power, limit, outstanding, shortfall (as printed, `units` says lakh / crore) |
| `warnings[]` | every document | `code`, `message`, `fieldId` (null for the whole document); `AI_DISMISSED`: duty-like sentences on a page that the Document Agent said are not covenants (page and reason in the message), for a person to check; they are not in `covenants[]` and keep the result `NEEDS_REVIEW` |

## 5. Limits and many users

- Per tenant waiting cap `DPS_QUEUE_MAX_QUEUED_PER_TENANT` (1000); per person (`X-User`)
  `DPS_QUEUE_MAX_QUEUED_PER_USER` (50); running caps per tenant and batch. Over a cap: 429 with `Retry-After`.
- Priority lanes: `ONBOARDING` runs first, then `AMENDMENT`, then `ASSESSMENT`; waiting jobs climb with age.
- The upload is streamed to disk and hashed on the way: memory does not grow with the number of uploads.
- The API runs as 2 replicas behind the TLS proxy; workers scale by adding containers (leases, no double work).
- Set the proxy's request body limit to `DPS_MAX_UPLOAD_MB` + 1 MB so an oversized upload stops at the edge.

## 6. DPS settings for the one API

| Setting | Value |
|---|---|
| `DPS_ROLLOUT_DEFAULT` | `ASSISTED` for the CTS pilot: every item comes back with `needsReview: true` and CTS reviews it. `SHADOW` (the production default when unset) sends **no result** to CTS; `NORMAL` only after the go-live checks (`docs/cts-dps/go-live.md`). Per type: `DPS_ROLLOUT_MODES`. |
| `DPS_AUTH_MODE` | `SERVICE_TOKEN` |
| `DPS_SERVICE_TOKEN_SHA256` | SHA-256 hex of the token CTS sends (the token stays in the vault) |
| `DPS_SERVICE_ALLOWED_NETWORKS` | CTS's address range as DPS sees it behind the proxy |
| `DPS_CORE_BASE_URL` | CTS base URL for the callback (through the CTS gateway or directly to covenant-service) |
| `DPS_EVENTS_PUSH_PATH` | `/api/v1/dps/callbacks` |
| `DPS_EVENTS_PUSH_SECRET` | Shared HMAC secret (vault); CTS verifies with it |
| `DPS_EVENTS_PUSH_MAX_RESULT_KB` | 512 (default) |
| `DPS_CORE_SERVICE_TOKEN` | Only if the CTS gateway requires a bearer token on the callback path |
| `DPS_MAX_UPLOAD_MB` | 50 (default) |
| Storage | The API container writes the store (`/dms/blobs`, read-write); workers read it (read-only). See `deploy/docker-compose.cts-dps.yml`. |

## 7. Try it

```bash
curl -sS -X POST "$DPS/dps/v1/documents" \
  -H "Authorization: Bearer $DPS_TOKEN" -H "Idempotency-Key: try-0001" -H "X-User: rm-test" \
  -F "file=@certificate.pdf;type=application/pdf" \
  -F 'request={"purpose":"ASSESSMENT","documentType":"COMPLIANCE_CERTIFICATE","cpId":"CP-1001","clientReference":"try-1"};type=application/json'
```

Then watch the callback receiver, or `GET $DPS/dps/v1/jobs/{jobId}` with the same token.

## 8. Library matching and formula checks (DPS calls CTS, read only)

DPS matches each covenant to the CTS library so `covenantMasterId` and the CTS measure codes are right. It asks
`GET /api/v1/dps-tools/covenant-library` first; the CTS app has no such route (it answers 500 or 404), so DPS reads
CTS's own `GET /api/v1/covenants?active=true&size=200&page=N` (`referencedMeasures` = measure codes;
CP-scoped custom covenants are skipped; at most 50 pages). Keys match exactly first, then without connector words
(`DEBT_TO_EBITDA` = `DEBT_EBITDA`). Formulas are checked with `POST /api/v1/formulas/validate`. DPS reaches both on
`DPS_CORE_BASE_URL` (covenant-service internal URL) with `DPS_CORE_SERVICE_TOKEN` when CTS requires one.
