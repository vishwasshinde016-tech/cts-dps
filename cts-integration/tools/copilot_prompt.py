"""Build the Copilot prompt for the CTS side of the DPS integration, and check it (29 Nov 2026).

The prompt is generated from real code: the CTS app as received (``--clean``) and the CTS app with DPS integrated and
tested (``--integrated``). Every new file is in it in full; every edit is an exact "find this / replace with" pair.

    python copilot_prompt.py build --clean <cts as received> --integrated <cts with dps> > ../COPILOT-PROMPT.md
    python copilot_prompt.py apply --prompt ../COPILOT-PROMPT.md --target <copy of the cts as received>
    python copilot_prompt.py check --integrated <cts with dps> --target <that copy>

``apply`` does what the prompt tells Copilot to do, literally; ``check`` proves the result equals the tested app,
so the prompt is complete and exact.
"""
# ruff: noqa: E501  (the prompt's Markdown tables are one line per row)

from __future__ import annotations

import argparse
import difflib
import os
import pathlib
import re
import sys

SKIP_DIRS = {"node_modules", "target", "dist", ".git", ".idea"}
# In the integrated app but not for Copilot: the DPS service copy (deployed from the DPS repo), the DBA's scripts
# (the DBA runs them by hand), the end-to-end test and the notes (all in the DPS repo's cts-integration/).
TOP_SKIP = {"dps", "database", "integration-test", "DPS-INTEGRATION.md", ".gitignore"}
LANG = {".java": "java", ".ts": "ts", ".tsx": "tsx", ".yml": "yaml", ".sql": "sql"}
DB_SCRIPT = "cts-integration/db/cts-db-update.sql"
EXPLAIN = {
    "covenant-service/src/main/java/com/crisil/covenant/dps/DpsProperties.java":
        "The DPS settings (covenant.dps.*): on/off, the DPS address, the token, the callback secret, the file limit.",
    "covenant-service/src/main/java/com/crisil/covenant/dps/DpsConfig.java":
        "The HTTP client for DPS, with the token on every call. Only exists when covenant.dps.enabled=true.",
    "covenant-service/src/main/java/com/crisil/covenant/dps/DpsClient.java":
        "The one call to DPS: POST /dps/v1/documents with the file and the request JSON.",
    "covenant-service/src/main/java/com/crisil/covenant/dps/DpsSubmissionService.java":
        "Checks the upload (purpose, document type, size) and sends it to DPS.",
    "covenant-service/src/main/java/com/crisil/covenant/dps/DpsJobs.java":
        "Reads what DPS found straight from DPS's tables in the same database (no copy in CTS).",
    "covenant-service/src/main/java/com/crisil/covenant/dps/DpsDocumentController.java":
        "The screen's API: upload a document for a CP, list its DPS documents, read one.",
    "covenant-service/src/main/java/com/crisil/covenant/dps/DpsCallbackController.java":
        "The one endpoint DPS calls when a document is finished; it checks the signature and answers 202.",
    "covenant-service/src/main/java/com/crisil/covenant/dps/DpsSignature.java":
        "Checks the X-DPS-Signature header: HMAC-SHA256 of the raw body, compared in constant time.",
    "covenant-service/src/main/resources/application.yml":
        "The DPS settings (off by default; secrets from environment variables) and a 50 MB upload limit (Spring's "
        "default is 1 MB; it also applies to the existing CTS uploads).",
    "covenant-service/src/test/java/com/crisil/covenant/dps/DpsClientTest.java":
        "Tests the one call against a stub DPS, including the retry when DPS is busy (502-504).",
    "covenant-service/src/test/java/com/crisil/covenant/dps/DpsSubmissionServiceTest.java":
        "Tests the upload checks: purpose, document type, empty and too-large files.",
    "covenant-service/src/test/java/com/crisil/covenant/dps/DpsSignatureTest.java":
        "Tests the callback signature check.",
    "covenant-service/src/test/java/com/crisil/covenant/dps/DpsJobsTest.java":
        "Tests the screens' view of a DPS job: every state, the error text, shadow mode, a broken result.",
    "covenant-service/src/test/java/com/crisil/covenant/dps/DpsControllersTest.java":
        "Tests the callback's signature answer (202 / 401) and the 3 screen endpoints (upload, list, one, 404).",
    "frontend/src/api/dps.ts": "The frontend calls for the DPS documents API, and the result types.",
    "frontend/src/pages/dps/DpsUploadModal.tsx":
        "The upload dialog: choose the file (and for an assessment the document type and period end), send it.",
    "frontend/src/pages/dps/DpsResultView.tsx":
        "Shows what DPS read: covenants, changes, figures, certificate statuses or stock lines, with page and quote.",
    "frontend/src/pages/dps/AssessmentDocuments.tsx":
        "The 'Documents read by DPS' box on the assessment page: each document's state, with 'View'.",
    "frontend/src/pages/dps/useDpsDocuments.ts": "Loads the CP's DPS documents and asks again while one is being read.",
    "frontend/src/pages/dps/libraryMatch.ts":
        "Finds the library covenant an agreement covenant matches (name, measure, direction); used by onboarding.",
    "frontend/src/pages/dps/libraryMatch.test.ts": "Tests for the library match rule.",
    "frontend/src/pages/onboarding/CpOnboardingWizard.tsx":
        "Onboarding: 'Upload agreement'. Agreement covenants in the library get a row with the agreement's value "
        "beside the library's (the person picks); the others are listed with 'Add as custom'.",
    "frontend/src/pages/monitoring/CpAssessmentPage.tsx":
        "Assessment page: 'Upload statement', the documents box, and the certificate line under each status.",
    "frontend/src/pages/monitoring/attachments.tsx":
        "'Upload certificate' also sends the certificate to DPS (it is stored as before).",
}

HEADER = """\
# Copilot prompt: integrate DPS into the CTS app

> Generated by `cts-integration/tools/copilot_prompt.py` from the CTS app as received and the CTS app with DPS
> integrated and tested end to end. Do not edit the code blocks by hand: they are the tested code.

## Your task (for GitHub Copilot)

You are changing the CTS app (`covenant-service` backend, `frontend`) so it uses DPS, the document processing
service. Follow these rules exactly:

1. Make **only** the changes below: {new} new files and {edits} edits in {edited} existing files. Do not change,
   reformat, rename or "improve" anything else. Do not add dependencies: everything used is already in the app.
2. **New file:** create it at the path given, with exactly the content given.
3. **Edit:** find the text under "Find" in that file. It occurs exactly once. Replace it with the text under
   "Replace with". Keep the file's existing line endings and indentation.
4. If a "Find" text is not in the file, or occurs more than once, **stop and report it**. Do not guess: the file
   differs from the version this prompt was made from.
5. Do not run the database script; the DBA does (see "Database").
6. When done, run the checks under "Verify" and report each result.

## The flows (read this first)

### The one API: one call in, one signed callback out

1. The person picks a file on a CTS screen. The browser sends it to covenant-service, through the gateway, with the
   person's login: `POST /api/v1/credit-proposals/{{cpId}}/dps-documents` (multipart: `file`, `purpose`, optional
   `documentType`, optional `asOfDate`).
2. covenant-service (`DpsSubmissionService`) checks purpose, document type, empty file and size (50 MB). It sends the
   file to DPS with **the one call**: `POST {{DPS_BASE_URL}}/dps/v1/documents`, multipart `file` + `request` JSON
   `{{"purpose", "documentType", "cpId", "clientReference", "asOfDate"}}`, headers `Authorization: Bearer <DPS_TOKEN>`,
   `Idempotency-Key: cts-<uuid>`, `X-User: <the person>`. If DPS answers 502, 503 or 504, `DpsClient` sends the same
   request again, twice at most; the same Idempotency-Key means DPS never makes a second job.
3. DPS answers `202` with `jobId` at once. The screen shows the document as "sent".
4. A DPS worker reads the document (below). DPS reads what it needs from the CTS tables in the shared database,
   read-only: the CP's approved covenants (for an amendment) and the loan currency (for a statement). **DPS calls no
   CTS API.**
5. When the document is finished, DPS calls covenant-service **once**: `POST /api/v1/dps/callbacks`, direct (not
   through the gateway), signed `X-DPS-Signature` (HMAC-SHA256 of the raw body with the shared secret).
   `DpsCallbackController` checks the signature (constant time) and answers `202`; a wrong signature gets `401`.
6. The screen asks `GET /api/v1/credit-proposals/{{cpId}}/dps-documents` every few seconds while a document is
   "sent". `DpsJobs` reads the state and the result straight from DPS's tables (`dps_job`, `dps_run`,
   `cov_document_upload`); CTS keeps no copy.

### How DPS reads a document

* **Type:** with a `documentType` DPS checks that the file reads as that type; without one it finds the type. Rules
  first; the AI model (the bank's Azure OpenAI) is asked only when the rules are unsure, and its answer must quote
  the document. A scan is read page by page as images.
* **A wrong document is flagged, not dropped:** e.g. a statement uploaded as a loan agreement comes back with a
  warning and `documentProfile.suggestedPurpose` (the screen where it belongs).
* **Every item carries its evidence:** page, quote, `readBy` (rules, AI or both) and whether a person must check it.
  In production every result waits for a person's check (`DPS_ROLLOUT_DEFAULT=ASSISTED`).

| Screen | purpose | documentType | DPS job | What comes back (`result`) |
|---|---|---|---|---|
| Covenant Onboarding, "Upload agreement" | `ONBOARDING` | `LOAN_AGREEMENT` or `SANCTION_LETTER` (none: DPS finds it) | `EXTRACT_AGREEMENT` / `EXTRACT_SANCTION` / `ONBOARD` | `covenants`: name, condition (e.g. `DSCR >= 1.3`), frequency, page, quote |
| Assess CP, "Upload statement" | `ASSESSMENT` | `FINANCIAL_STATEMENT`, `COMPLIANCE_CERTIFICATE` or `STOCK_STATEMENT` | `EXTRACT_STATEMENT` / `EXTRACT_CERTIFICATE` / `EXTRACT_STOCK_STATEMENT` | `figures` / `certificateStatuses` / `stockStatement` |
| Assess CP, existing "Upload certificate" | `ASSESSMENT` | `COMPLIANCE_CERTIFICATE` | `EXTRACT_CERTIFICATE` | `certificateStatuses`: what the borrower declared per covenant |
| (Amendment screen: later, the API is ready) | `AMENDMENT` | `AMENDMENT` or `WAIVER_CONSENT` | `EXTRACT_AMENDMENT` / `EXTRACT_WAIVER` | `amendmentChanges` against the CP's approved covenants |

### The screens, step by step

**Covenant Onboarding (choose a CP):**
1. The library rows load as today. The person clicks "Upload agreement" and picks the loan agreement.
2. When DPS has read it, each agreement covenant is matched to the library (`libraryMatch.ts`: same name, or the same
   measure and direction, e.g. "Minimum DSCR").
3. A match: the row shows the agreement's value beside the library's ("Use agreement value" / "Use library value").
   The person decides; the row stays unticked until the person ticks it.
4. No match: the covenant is listed under the grid with "Add as custom", which opens the existing custom-covenant
   form prefilled.
5. Nothing is applied until the person presses the existing "Confirm and apply".

**Monitoring, Assess CP:**
1. "Upload statement": the person picks the type (financial statement, compliance certificate, stock statement) and
   the period end, then the file.
2. The "Documents read by DPS" box lists each document with its state (sent, read - please check, done, failed);
   "View" shows what DPS read, with page and quote.
3. A compliance certificate (from "Upload statement" or the existing "Upload certificate", which also still stores
   it as before) adds a line under each covenant's status: what the certificate declared, e.g. "Certificate:
   complied (1.45)".

States the screens show: `sent` (DPS is reading), `needs_review` (read, a person should check), `done`, `failed`
(with `error`). Errors from the upload: `400` `INVALID_PURPOSE` / `INVALID_DOCUMENT_TYPE` / `EMPTY_FILE`, `413`
`FILE_TOO_LARGE`, and DPS's own refusal as `DPS_REFUSED` (e.g. an amendment for a CP with no approved covenants,
`BASE_REQUIRED`; a file whose content is not its type, `FILE_REFUSED`). A statement in another currency than the loan
is read and shown with a warning; its figures are only stored once an FX rate is given.

## Database

Do not add a database script to the CTS app. The DBA runs the DPS repo's `{db}` once, by hand, before
covenant-service starts with DPS on (its header and `cts-integration/README.md` say how; `cts-db-rollback.sql` undoes
it). It only adds: columns, the 7 `dps_*` tables, triggers, 3 inactive rows and the `dps_app` login. No CTS table or
column is changed or removed.

## Configuration (office / each environment)

covenant-service reads these environment variables (see the `covenant.dps` block in `application.yml`):

| Variable | Value |
|---|---|
| `DPS_ENABLED` | `true` to switch DPS on (default `false`: the DPS API is not there, the DPS buttons show an error) |
| `DPS_BASE_URL` | the DPS address, e.g. `http://dps-api:9400` |
| `DPS_TOKEN` | the service token DPS accepts (vault) |
| `DPS_CALLBACK_SECRET` | the secret DPS signs callbacks with (vault; same value as DPS's `DPS_EVENTS_PUSH_SECRET`) |

DPS must reach covenant-service directly (not through the gateway) for the callback:
`DPS_CORE_BASE_URL=http://<covenant-service host>:9310`, `DPS_EVENTS_PUSH_PATH=/api/v1/dps/callbacks`, and its
database URL uses the `dps_app` account the script creates.

"""

VERIFY = """\
## Verify

1. Backend builds and its tests pass: `cd covenant-service && mvn -q package` (or the team's usual build).
2. Frontend: `cd frontend && npm run build` and `npm run lint` (or `npx tsc --noEmit`) pass with no new errors.
3. With `DPS_ENABLED=false` covenant-service starts exactly as before (the DPS classes are not loaded).
4. After the DBA ran the script and with `DPS_ENABLED=true`: covenant-service starts (`ddl-auto: validate` passes),
   then run the DPS repo's `cts-integration/test/cts_integration_test.py` against this environment; it must end with
   `0 failed` (a skip says why, e.g. the gateway runs in dev mode).
5. In the UI:
   * Covenant Onboarding (choose a CP): "Upload agreement" with a loan agreement. Its covenants in the library show a
     row with the agreement's value beside the library's; the others are listed with "Add as custom".
   * Monitoring, Assess CP: "Upload statement" with a financial statement. It shows in "Documents read by DPS" and
     reaches "Read, please check"; "View" shows the figures. "Upload certificate" also lists the certificate there.

## Report back

List every file you created or edited, each Verify result, and anything you could not do (with the reason).
"""


def files(root: pathlib.Path) -> set[str]:
    out = set()
    for folder, dirs, names in os.walk(root):  # prunes skipped folders (node_modules may be a junction)
        rel = pathlib.Path(folder).relative_to(root)
        top = rel == pathlib.Path(".")
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not (top and d in TOP_SKIP)]
        out.update((rel / n).as_posix() for n in names if not (top and n in TOP_SKIP))
    return out


def same(a: pathlib.Path, b: pathlib.Path) -> bool:
    """Equal content, line endings ignored (works for binary files too)."""
    return a.read_bytes().replace(b"\r\n", b"\n") == b.read_bytes().replace(b"\r\n", b"\n")


def text(p: pathlib.Path) -> list[str]:
    return p.read_text(encoding="utf-8").replace("\r\n", "\n").splitlines(keepends=True)


def hunks(old: list[str], new: list[str]) -> list[tuple[str, str]]:
    """Find/replace pairs with enough context that each "find" occurs once in the old file."""
    pairs = []
    whole = "".join(old)
    for group in difflib.SequenceMatcher(None, old, new, autojunk=False).get_grouped_opcodes(3):
        i1, i2, j1, j2 = group[0][1], group[-1][2], group[0][3], group[-1][4]
        while whole.count("".join(old[i1:i2])) != 1 and (i1 > 0 or i2 < len(old)):
            i1, i2 = max(0, i1 - 1), min(len(old), i2 + 1)
            j1, j2 = max(0, j1 - 1), min(len(new), j2 + 1)
        pairs.append(("".join(old[i1:i2]), "".join(new[j1:j2])))
    return pairs


def fence(body: str, lang: str) -> str:
    ticks = "````" if "```" in body else "```"
    return f"{ticks}{lang}\n{body if body.endswith(chr(10)) else body + chr(10)}{ticks}\n"


def build(clean: pathlib.Path, integrated: pathlib.Path) -> str:
    a, b = files(clean), files(integrated)
    new = sorted(b - a)
    edited = sorted(p for p in a & b if not same(clean / p, integrated / p))
    if a - b:
        sys.exit(f"files removed by the integration (not expected): {sorted(a - b)}")
    edit_pairs = {p: hunks(text(clean / p), text(integrated / p)) for p in edited}
    out = [HEADER.format(new=len(new), edits=sum(map(len, edit_pairs.values())), edited=len(edited), db=DB_SCRIPT)]
    out.append("## Changes at a glance\n\n| # | File | Change | What it is |\n|---|---|---|---|\n")
    for n, p in enumerate(new + edited, 1):
        out.append(f"| {n} | `{p}` | {'new' if p in new else 'edit'} | {EXPLAIN.get(p, '')} |\n")
    out.append("\n## New files\n\n")
    for p in new:
        out.append(f"### New file: `{p}`\n\n{EXPLAIN.get(p, '')}\n\n"
                   f"{fence(''.join(text(integrated / p)), LANG.get(pathlib.Path(p).suffix, ''))}\n")
    out.append("## Edits\n\n")
    for p in edited:
        out.append(f"### Edit file: `{p}`\n\n{EXPLAIN.get(p, '')}\n\n")
        for k, (old, new_text) in enumerate(edit_pairs[p], 1):
            lang = LANG.get(pathlib.Path(p).suffix, "")
            out.append(f"#### Edit {k} of {len(edit_pairs[p])} in `{p}`\n\nFind:\n\n{fence(old, lang)}\n"
                       f"Replace with:\n\n{fence(new_text, lang)}\n")
    out.append(VERIFY)
    return "".join(out)


BLOCK = re.compile(r"(`{3,4})[a-z]*\n(.*?)\1\n", re.S)


def apply(prompt: str, target: pathlib.Path) -> None:
    for section in re.split(r"\n(?=### (?:New|Edit) file: )", prompt)[1:]:
        path = re.match(r"### (?:New|Edit) file: `([^`]+)`", section).group(1)
        dest = target / path
        if section.startswith("### New file"):
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(BLOCK.search(section).group(2), encoding="utf-8", newline="\n")
            print(f"new   {path}")
            continue
        raw = dest.read_bytes().decode("utf-8")
        crlf = "\r\n" in raw
        body = raw.replace("\r\n", "\n")
        blocks = [m.group(2) for m in BLOCK.finditer(section)]
        for old, new_text in zip(blocks[::2], blocks[1::2], strict=True):
            if body.count(old) != 1:
                sys.exit(f"STOP: the 'Find' text occurs {body.count(old)} times in {path}")
            body = body.replace(old, new_text)
        dest.write_bytes((body.replace("\n", "\r\n") if crlf else body).encode("utf-8"))
        print(f"edit  {path} ({len(blocks) // 2})")


def check(integrated: pathlib.Path, target: pathlib.Path) -> int:
    a, b = files(integrated), files(target)
    bad = [f"only in the tested app: {p}" for p in sorted(a - b)] + [f"only in the copy: {p}" for p in sorted(b - a)]
    bad += [f"differs: {p}" for p in sorted(a & b) if not same(integrated / p, target / p)]
    print("\n".join(bad) if bad else f"IDENTICAL: {len(a)} files (line endings ignored)")
    return 1 if bad else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=("build", "apply", "check"))
    ap.add_argument("--clean", type=pathlib.Path)
    ap.add_argument("--integrated", type=pathlib.Path)
    ap.add_argument("--prompt", type=pathlib.Path)
    ap.add_argument("--target", type=pathlib.Path)
    args = ap.parse_args()
    if args.action == "build":
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
        print(build(args.clean, args.integrated), end="")
    elif args.action == "apply":
        apply(args.prompt.read_text(encoding="utf-8"), args.target)
    else:
        sys.exit(check(args.integrated, args.target))
