"""Build CTS-DPS-INTEGRATION-GUIDE.pdf: how many APIs, and how each flow works in the CTS app (30 Nov 2026).

    python integration_guide.py            # writes ../CTS-DPS-INTEGRATION-GUIDE.pdf

Every fact in it comes from the code: dps/src/dps/api/one_api.py (routes), callback.py (the callback), app_view.py
(the result), the CTS classes in covenant-service .../dps/ and the screens in frontend/src/pages/dps/.
"""
# ruff: noqa: E501  (the guide's sentences and table rows are one line each)

from __future__ import annotations

import pathlib

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUT = pathlib.Path(__file__).resolve().parent.parent / "CTS-DPS-INTEGRATION-GUIDE.pdf"
NAVY, BLUE, TEAL, GREY, LIGHT = (colors.HexColor(c) for c in ("#1F3A5F", "#2F6FB2", "#2E8B7A", "#5B6770", "#EEF3F8"))
AMBER = colors.HexColor("#B7791F")
W = A4[0] - 36 * mm

ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Heading1"], textColor=NAVY, fontSize=17, spaceBefore=4, spaceAfter=8)
H2 = ParagraphStyle("H2", parent=ss["Heading2"], textColor=BLUE, fontSize=13, spaceBefore=10, spaceAfter=5)
H3 = ParagraphStyle("H3", parent=ss["Heading3"], textColor=NAVY, fontSize=11, spaceBefore=8, spaceAfter=3)
BODY = ParagraphStyle("B", parent=ss["BodyText"], fontSize=9.5, leading=13, alignment=TA_LEFT, spaceAfter=4)
SMALL = ParagraphStyle("S", parent=BODY, fontSize=8.3, leading=10.5)
CELL = ParagraphStyle("C", parent=BODY, fontSize=8.3, leading=10.4, spaceAfter=0)
CELLB = ParagraphStyle("CB", parent=CELL, fontName="Helvetica-Bold")
CODE = ParagraphStyle("K", parent=BODY, fontName="Courier", fontSize=8, leading=10, backColor=LIGHT,
                      borderPadding=4, spaceBefore=2, spaceAfter=6)
NOTE = ParagraphStyle("N", parent=BODY, backColor=colors.HexColor("#FFF6E5"), borderColor=AMBER, borderWidth=0.6,
                      borderPadding=5, spaceBefore=4, spaceAfter=8)


def p(text: str, style=BODY) -> Paragraph:
    return Paragraph(text, style)


def code(text: str) -> Paragraph:
    return Paragraph(text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")
                     .replace("  ", "&nbsp;&nbsp;"), CODE)


def table(rows: list[list[str]], widths: list[float], head: bool = True) -> Table:
    data = [[Paragraph(c, CELLB if head and i == 0 else CELL) for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=[w * W for w in widths], repeatRows=1 if head else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C5CED6")),
             ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if head:
        style += [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
        data[0] = [Paragraph(f'<font color="white">{c}</font>', CELLB) for c in rows[0]]
        t = Table(data, colWidths=[w * W for w in widths], repeatRows=1)
    style += [("ROWBACKGROUNDS", (0, 1 if head else 0), (-1, -1), [colors.white, LIGHT])]
    t.setStyle(TableStyle(style))
    return t


# ---------- diagrams ----------

def _box(d: Drawing, x, y, w, h, title, sub="", fill=BLUE):
    d.add(Rect(x, y, w, h, rx=5, ry=5, fillColor=fill, strokeColor=fill))
    d.add(String(x + w / 2, y + h - 13, title, fontName="Helvetica-Bold", fontSize=8.5, fillColor=colors.white,
                 textAnchor="middle"))
    for i, line in enumerate(sub.split("\n") if sub else []):
        d.add(String(x + w / 2, y + h - 25 - i * 10, line, fontName="Helvetica", fontSize=7, fillColor=colors.white,
                     textAnchor="middle"))


def _arrow(d: Drawing, x1, y1, x2, y2, label="", color=GREY, dy=4, size=7.0):
    d.add(Line(x1, y1, x2, y2, strokeColor=color, strokeWidth=1.2))
    import math

    a = math.atan2(y2 - y1, x2 - x1)
    h = 6
    d.add(Polygon([x2, y2, x2 - h * math.cos(a - 0.4), y2 - h * math.sin(a - 0.4),
                   x2 - h * math.cos(a + 0.4), y2 - h * math.sin(a + 0.4)], fillColor=color, strokeColor=color))
    if label:
        d.add(String((x1 + x2) / 2, (y1 + y2) / 2 + dy, label, fontName="Helvetica", fontSize=size,
                     fillColor=color, textAnchor="middle"))


def system_diagram() -> Drawing:
    d = Drawing(W, 250)
    _box(d, 0, 175, 95, 50, "CTS screens", "browser (React)", NAVY)
    _box(d, 125, 175, 95, 50, "API gateway", ":9315, user login", NAVY)
    _box(d, 250, 175, 110, 50, "covenant-service", ":9310\nDps* classes", NAVY)
    _box(d, 395, 175, 115, 50, "DPS API", ":9400\nPOST /dps/v1/documents", TEAL)
    _box(d, 395, 85, 115, 55, "DPS workers", "queue dps_job\nrules first, AI if unsure", TEAL)
    _box(d, 285, 85, 95, 55, "Azure OpenAI", "the bank's model\n(if rules unsure)", GREY)
    _box(d, 125, 5, 385, 45, "MySQL cov_monitoring (one database)", "39 CTS tables + 7 dps_* tables", AMBER)
    _arrow(d, 95, 205, 125, 205, "upload")
    _arrow(d, 220, 205, 250, 205, "")
    _arrow(d, 360, 212, 395, 212, "1 call", NAVY)
    _arrow(d, 395, 190, 360, 190, "callback", TEAL, dy=-11)
    _arrow(d, 452, 175, 452, 140, "")
    _arrow(d, 395, 112, 380, 112, "")
    _arrow(d, 452, 85, 452, 50, "")
    _arrow(d, 262, 175, 262, 50, "", NAVY)
    d.add(String(258, 120, "reads results", fontName="Helvetica", fontSize=7, fillColor=NAVY, textAnchor="end"))
    for y, name, color in ((121, "CTS", NAVY), (105, "DPS", TEAL)):
        d.add(Rect(0, y, 9, 9, fillColor=color, strokeColor=color))
        d.add(String(13, y + 1, name, fontName="Helvetica", fontSize=7.5, fillColor=GREY))
    d.add(String(458, 64, "writes", fontName="Helvetica", fontSize=7, fillColor=TEAL))
    return d


def flow_diagram(steps: list[tuple[str, str, colors.Color]]) -> Drawing:
    n = len(steps)
    gap = 10
    bw = (W - gap * (n - 1)) / n
    d = Drawing(W, 70)
    for i, (title, sub, color) in enumerate(steps):
        x = i * (bw + gap)
        _box(d, x, 5, bw, 60, title, sub, color)
        if i:
            _arrow(d, x - gap, 35, x, 35)
    return d


# ---------- content ----------

def build() -> None:
    s: list = []
    s += [Spacer(1, 30 * mm), p("CTS + DPS", ParagraphStyle("T0", parent=H1, fontSize=30, leading=34)),
          p("Integration guide: the APIs and every flow", ParagraphStyle("T1", parent=H1, fontSize=18,
                                                                         textColor=BLUE)),
          Spacer(1, 8 * mm),
          p("For the CTS developer, the DBA and the reviewer. How DPS (the document processing service) is integrated "
            "into the CTS app, how many APIs there are, and how each document flow works from the screen to the "
            "database."),
          Spacer(1, 6 * mm),
          table([["", ""],
                 ["DPS (public repo)", "github.com/vishwasshinde016-tech/cts-dps (main). Folder <b>cts-integration/</b>: "
                                       "this guide, COPILOT-PROMPT.md, db/ (DBA script, rollback, README-DBA.md), test/"],
                 ["CTS with DPS (private repo)", "github.com/vishwasshinde016-tech/cts-with-dps (main): the office "
                                                 "CTS build with DPS integrated and tested, DPS copy in dps/"],
                 ["Tested", "30 Nov 2026: end to end through the CTS API on MySQL 8.4 (office data): 205 passed, 0 "
                            "failed, 2 skipped. DPS suites on SQLite and MySQL in CI: all passed."]],
                [0.27, 0.73], head=False),
          PageBreak()]

    # 1 how many APIs
    s += [p("1. How many APIs", H1),
          p("<b>Between CTS and DPS there are 2 APIs: one call in and one callback out.</b> DPS asks CTS nothing else; "
            "what DPS needs from CTS (a CP's approved covenants, its loan currency) it reads from the shared "
            "database, read-only. Inside CTS, the screens use 3 endpoints of covenant-service."),
          table([["#", "API", "Who calls whom", "What for"],
                 ["1", "<b>POST /dps/v1/documents</b>", "covenant-service -> DPS", "The one call: a file and what it is for. DPS answers 202 with a jobId at once."],
                 ["2", "<b>POST /api/v1/dps/callbacks</b>", "DPS -> covenant-service", "The one callback: the document is finished (done, needs review or failed). Signed with X-DPS-Signature; CTS answers 202."],
                 ["3", "POST /api/v1/credit-proposals/{cpId}/dps-documents", "screen -> covenant-service", "Upload a document for a CP (multipart). CTS checks it and makes call 1."],
                 ["4", "GET /api/v1/credit-proposals/{cpId}/dps-documents", "screen -> covenant-service", "The CP's DPS documents, newest first, with state and result."],
                 ["5", "GET /api/v1/credit-proposals/{cpId}/dps-documents/{jobId}", "screen -> covenant-service", "One document (the screen asks every few seconds while it is being read)."]],
                [0.04, 0.36, 0.2, 0.4]),
          Spacer(1, 4),
          p("So: <b>2 integration APIs</b> (1 and 2) and <b>3 CTS screen APIs</b> (3 to 5). Nothing else is needed "
            "for the flows in this guide."),
          p("<b>DPS has more endpoints, for support and operations only</b> (not called by CTS today): job status and "
            "result (<i>GET /dps/v1/jobs/{id}</i>, <i>/result</i>), retry and cancel, the review that a person does "
            "on a result (<i>GET/POST /dps/v1/jobs/{id}/review</i>, <i>POST /close</i>), page images, queue and quality "
            "reports, health (<i>/health</i>, <i>/health/ready</i>). <i>POST /dps/v1/jobs/{id}/review</i> is the one "
            "the CTS developer adds when the assessment review screen is built: it is how a person's approval stores "
            "the statement's figures in cov_staging_value (see 4.4).", NOTE),
          p("The whole picture", H2), system_diagram(),
          p("covenant-service calls DPS directly (not through the gateway), and DPS calls covenant-service directly "
            "for the callback. Both use the one database cov_monitoring: DPS as the login <i>dps_app</i>, CTS with "
            "its own login.", SMALL),
          PageBreak()]

    # 2 API 1
    s += [p("2. API 1: the one call (CTS -> DPS)", H1),
          code("POST {DPS_BASE_URL}/dps/v1/documents        multipart/form-data\n"
               "Authorization: Bearer <DPS_TOKEN>\nIdempotency-Key: cts-<uuid>     (the same key on a retry)\n"
               "X-User: <the person who uploaded>\n\n"
               "part file    = the document (PDF, DOCX, XLSX, XLS, CSV, PNG, JPEG; 50 MB at most)\n"
               "part request = {\"purpose\": \"ASSESSMENT\", \"documentType\": \"FINANCIAL_STATEMENT\",\n"
               "                \"cpId\": \"CP-1001\", \"clientReference\": \"cts-<uuid>\", \"asOfDate\": \"2026-03-31\"}"),
          p("Answer", H3),
          code("202 {\"jobId\": \"...\", \"documentVersionId\": \"sha256-...\", \"status\": \"QUEUED\",\n"
               "     \"duplicate\": false, \"clientReference\": \"cts-...\", \"links\": {...}}\n"
               "200 the same, \"duplicate\": true   (the same file for the same CP was already read: no second reading)"),
          p("What DPS does with purpose and documentType", H3),
          table([["purpose", "documentType", "DPS job", "Result holds"],
                 ["ONBOARDING", "LOAN_AGREEMENT", "EXTRACT_AGREEMENT", "covenants"],
                 ["ONBOARDING", "SANCTION_LETTER", "EXTRACT_SANCTION", "covenants"],
                 ["ONBOARDING", "(none)", "ONBOARD: DPS finds the type", "covenants"],
                 ["AMENDMENT", "AMENDMENT", "EXTRACT_AMENDMENT", "amendmentChanges"],
                 ["AMENDMENT", "WAIVER_CONSENT", "EXTRACT_WAIVER", "amendmentChanges"],
                 ["AMENDMENT", "(none)", "EXTRACT_AMENDMENT; a waiver is found and read as one", "amendmentChanges"],
                 ["ASSESSMENT", "FINANCIAL_STATEMENT", "EXTRACT_STATEMENT", "figures"],
                 ["ASSESSMENT", "COMPLIANCE_CERTIFICATE", "EXTRACT_CERTIFICATE", "certificateStatuses"],
                 ["ASSESSMENT", "STOCK_STATEMENT", "EXTRACT_STOCK_STATEMENT", "stockStatement, figures"],
                 ["ASSESSMENT", "(none)", "AUTO: DPS finds the type", "whatever the type gives"]],
                [0.17, 0.3, 0.33, 0.2]),
          Spacer(1, 4),
          p("Any other pair is refused (400 INVALID_INPUT). A type the person chose is still checked: if the document "
            "reads as another type, the result carries a TYPE_MISMATCH warning and waits for a person (it is never "
            "silently read with the wrong reader's answer accepted)."),
          p("Errors", H3),
          table([["HTTP", "code", "When"],
                 ["400", "VALIDATION_FAILED / INVALID_INPUT", "the request part is not valid, or the type does not fit the purpose"],
                 ["400", "BASE_REQUIRED", "an amendment for a CP with no approved covenants in CTS"],
                 ["400 / 413", "EMPTY_FILE / FILE_TOO_LARGE", "empty file, or over 50 MB"],
                 ["400 / 422", "UNSUPPORTED_FORMAT / FILE_REFUSED", "not a supported format; content not of its type, macros"],
                 ["401", "", "wrong token, or a caller outside DPS_SERVICE_ALLOWED_NETWORKS"],
                 ["409", "IDEMPOTENCY_KEY_REUSED", "the same key with a different request"],
                 ["429", "USER_QUEUE_FULL / QUEUE_FULL", "too many documents waiting (Retry-After)"],
                 ["502-504", "", "DPS busy: CTS's DpsClient sends the same request again, twice at most"]],
                [0.12, 0.33, 0.55]),
          p("In CTS, any refusal from DPS reaches the screen as DPS_REFUSED with DPS's status; CTS's own checks give "
            "INVALID_PURPOSE, INVALID_DOCUMENT_TYPE, EMPTY_FILE (400) and FILE_TOO_LARGE (413).", SMALL),
          PageBreak()]

    # 3 API 2
    s += [p("3. API 2: the one callback (DPS -> CTS)", H1),
          code("POST {DPS_CORE_BASE_URL}/api/v1/dps/callbacks     application/json\n"
               "X-DPS-Signature: sha256=<HMAC-SHA256 of the exact body bytes, key DPS_EVENTS_PUSH_SECRET>\n\n"
               "{\"events\": [{\"eventId\": \"...\", \"seq\": 42, \"type\": \"dps.extraction.needs_review\",\n"
               "   \"jobId\": \"...\", \"documentVersionId\": \"...\", \"occurredAt\": \"...\",\n"
               "   \"payload\": {\"clientReference\": \"cts-...\", \"resultUrl\": \"/dps/v1/jobs/.../result\",\n"
               "               \"result\": { dps.app-result/1.0 } }}]}"),
          table([["Event type", "Means"],
                 ["dps.extraction.completed", "read; nothing for a person to check (with result)"],
                 ["dps.extraction.needs_review", "read; a person should check (with result). In production every result waits for a person (DPS_ROLLOUT_DEFAULT=ASSISTED)"],
                 ["dps.job.failed / dps.job.dead", "could not be read (errorCode, message): e.g. an encrypted or damaged file"],
                 ["dps.job.cancelled", "cancelled"]],
                [0.35, 0.65]),
          Spacer(1, 4),
          p("CTS (DpsCallbackController) checks the signature in constant time: 202 when it is right, 401 when it is "
            "missing or wrong. DPS sends the events in order and moves on only after a 2xx; if CTS is down it tries "
            "again every 30 seconds (at least once delivery, CTS de-duplicates by eventId). One event whose result "
            "cannot be built never blocks the others: it goes without its result, with resultError, and CTS reads "
            "the result from the tables anyway."),
          p("The result (dps.app-result/1.0)", H2),
          table([["Part", "What it holds"],
                 ["documentProfile", "documentType (what the document really is), suggestedPurpose (the screen where it belongs, when it was uploaded on the wrong one), page count, legibility"],
                 ["covenants", "agreement or sanction letter: name, category FINANCIAL / NON_FINANCIAL, expression (e.g. DSCR >= 1.30), frequency, start date"],
                 ["amendmentChanges", "amendment or waiver: the applied covenant, change (THRESHOLD_CHANGED, ADDED, REMOVED, WAIVED ...), from, to, effective date"],
                 ["figures", "statement: key, label as printed, value, unit, period end"],
                 ["certificateStatuses", "certificate: covenant, figure, declared COMPLIED / BREACHED / NOT_STATED"],
                 ["stockStatement", "stock statement: stock, debtors, creditors, drawing power ..."],
                 ["warnings", "plain-English warnings with a code (TYPE_MISMATCH, CURRENCY_DIFFERS, ...)"],
                 ["every item", "evidence: page and quote; readBy RULES / AI / RULES_AND_AI; needsReview; confidence"]],
                [0.22, 0.78]),
          PageBreak()]

    # 4 flows
    s += [p("4. The flows in the CTS app", H1),
          p("Every flow is the same 6 steps; only the screen, the purpose and what comes back differ."),
          flow_diagram([("1 Screen", "person picks\nthe file", NAVY), ("2 CTS", "checks it,\nmakes call 1", NAVY),
                        ("3 DPS", "202 jobId,\nqueued", TEAL), ("4 Worker", "reads it:\nrules, then AI", TEAL),
                        ("5 Callback", "signed,\nto CTS", TEAL), ("6 Screen", "shows the\nresult", NAVY)]),
          p("While DPS reads (step 4) the screen shows <b>sent</b> and asks API 5 every few seconds. Then it shows "
            "<b>needs_review</b> (read, a person should check), <b>done</b>, or <b>failed</b> with the reason.", SMALL)]

    s += [KeepTogether([
        p("4.1 Onboarding: the loan agreement or sanction letter", H2),
        p("<b>Screen:</b> Covenant Onboarding, choose a CP, button <b>Upload agreement</b> (next to Add custom "
          "covenant). <b>Call:</b> purpose ONBOARDING, documentType LOAN_AGREEMENT or SANCTION_LETTER, or none."),
        flow_diagram([("Upload agreement", "CP's onboarding grid", NAVY), ("DPS reads", "covenants with\npage + quote", TEAL),
                      ("Match library", "libraryMatch.ts:\nname or measure", NAVY), ("Person decides", "agreement value\nor library value", NAVY),
                      ("Confirm and apply", "the existing button", NAVY)]),
        p("A covenant that is in the CTS library gets its row with the agreement's value beside the library's value "
          "(\"Use agreement value\" / \"Use library value\"); the row stays unticked until the person ticks it. A "
          "covenant not in the library is listed under the grid with <b>Add as custom</b>, which opens the existing "
          "custom-covenant form prefilled. Nothing is applied until <b>Confirm and apply</b>. A document that is not "
          "an agreement (a statement uploaded here) is flagged with its suggested screen.")])]

    s += [KeepTogether([
        p("4.2 Assessment: financial statement, compliance certificate, stock statement", H2),
        p("<b>Screen:</b> Monitoring, Assess CP, button <b>Upload statement</b> (next to Cycle history): the person "
          "picks the type and the period end. <b>Call:</b> purpose ASSESSMENT with FINANCIAL_STATEMENT, "
          "COMPLIANCE_CERTIFICATE or STOCK_STATEMENT (or none: DPS finds it), asOfDate."),
        flow_diagram([("Upload statement", "type + period end", NAVY), ("DPS reads", "figures / statuses /\nstock lines", TEAL),
                      ("Documents read by DPS", "the new box:\nstate + View", NAVY), ("Certificate line", "under each\ncovenant status", NAVY)]),
        p("The box <b>Documents read by DPS</b> lists each document with its state; <b>View</b> shows what DPS read "
          "with page and quote. For a statement DPS takes the loan currency from CTS (cov_credit_proposal_cache); a "
          "statement in another currency is read and shown with a CURRENCY_DIFFERS warning, and its figures are not "
          "stored until an FX rate is given.")])]

    s += [KeepTogether([
        p("4.3 Assessment: the existing \"Upload certificate\"", H2),
        p("The existing button stores the certificate in CTS exactly as before, <b>and</b> sends it to DPS "
          "(purpose ASSESSMENT, COMPLIANCE_CERTIFICATE). What the certificate declared shows under each covenant's "
          "status, e.g. <i>Certificate: complied (1.45)</i>."),
        flow_diagram([("Upload certificate", "existing button", NAVY), ("CTS stores it", "as today", NAVY),
                      ("Also to DPS", "call 1", TEAL), ("Status line", "Certificate:\ncomplied (1.45)", NAVY)])])]

    s += [KeepTogether([
        p("4.4 Figures into CTS (cov_staging_value)", H2),
        p("A statement's figures are stored for CTS only after a person approved them: <i>POST "
          "/dps/v1/jobs/{jobId}/review</i> with the decisions (or <i>/close</i>), then DPS writes the approved figures "
          "into cov_staging_value under its own 2 data sources (inactive, so CTS's own ingestion never pulls them; a "
          "CTS measure points at them to use DPS figures). DPS never reads, replaces or deletes a figure CTS ingested "
          "itself. <b>The CTS screen for this review is not built yet</b>: it comes with the assessment flow the CTS "
          "developer builds; the DPS side is ready and tested (the end-to-end test does it with the API).", NOTE)])]

    s += [KeepTogether([
        p("4.5 Amendment and waiver (the CTS screen comes later)", H2),
        p("<b>Call:</b> purpose AMENDMENT with AMENDMENT or WAIVER_CONSENT (or none). DPS reads the CP's approved "
          "covenants itself from CTS (cov_applied_covenant + cov_covenant_master) and answers with "
          "<b>amendmentChanges</b>: which applied covenant changes, from what to what, from when. A CP with no "
          "approved covenants is refused (BASE_REQUIRED). The DPS side is ready and tested; the CTS screen with its "
          "button is planned for later."),
        flow_diagram([("Upload amendment", "(screen later)", GREY), ("DPS reads CP's", "approved covenants\nfrom CTS", TEAL),
                      ("DPS reads", "the changes", TEAL), ("Person decides", "apply each change", GREY)])])]

    s += [p("4.6 What happens when ...", H2),
          table([["Case", "What DPS and CTS do"],
                 ["the wrong document on the wrong screen", "read as what it really is; TYPE_MISMATCH warning, suggestedPurpose; waits for a person. Example: the waiver sample uploaded as an amendment"],
                 ["the same file twice for the same CP", "the same job comes back (no second reading); the second upload gets its own callback"],
                 ["DPS is busy or restarting", "CTS retries 502-504 twice with the same Idempotency-Key; DPS answers 503 BUSY_RETRY on a database hiccup"],
                 ["CTS is down when DPS finishes", "the callback is retried every 30 s until CTS answers"],
                 ["a scan or a photo", "DPS reads it page by page as images (vision model)"],
                 ["a damaged, encrypted or macro file", "refused at upload (FILE_REFUSED) or the job fails with the reason"],
                 ["a worker stops mid-document", "its lease runs out; another worker takes the job; a file that stops a worker twice is set aside (DEAD)"]],
                [0.33, 0.67]),
          PageBreak()]

    # 5 database
    s += [p("5. The database", H1),
          p("One script for the DBA: <b>db/cts-db-update.sql</b> (rollback: db/cts-db-rollback.sql; instructions: "
            "db/README-DBA.md). It only adds; no CTS column, constraint or row is changed or dropped. 39 tables become "
            "46."),
          table([["Table", "What it holds"],
                 ["dps_job", "one row per document job: status, lease, attempts, Idempotency-Key, CTS's clientReference"],
                 ["dps_run", "each result; app_result_json is the result the screens show"],
                 ["dps_document_cp_link", "the CPs a document belongs to"],
                 ["dps_review_decision", "every reviewer decision (append-only)"],
                 ["dps_event_feed", "the events of the callback, in order"],
                 ["dps_control", "small control rows: push cursor, scheduler lock, limits, caches"],
                 ["dps_trace", "history and diagnostics: attempts, AI calls, tokens and cost"],
                 ["cov_document_upload (+11 dps_ columns)", "the documents DPS received (dps_status set); CTS's own rows untouched"],
                 ["cov_staging_value (+10 dps_ columns)", "approved figures under DPS's 2 data sources only"],
                 ["cov_ops_audit (+6 dps_ columns)", "DPS's audit rows and daily seals (append-only)"],
                 ["cov_applied_covenant (C1 fix)", "4 columns the CTS code reads, kept equal to the old ones by 2 triggers"]],
                [0.34, 0.66]),
          Spacer(1, 4),
          p("The login <b>dps_app</b> may change only DPS's tables and its own rows in the 2 shared tables, insert "
            "audit rows, and read 3 CTS tables (applied covenants, covenant library, CP cache). On AWS RDS set "
            "log_bin_trust_function_creators = 1 first (the script header says why)."),

          p("6. Configuration", H1),
          table([["Where", "Setting", "Value"],
                 ["covenant-service", "DPS_ENABLED", "true (false: the DPS API is not there, the DPS buttons show an error)"],
                 ["covenant-service", "DPS_BASE_URL", "DPS's address, e.g. http://dps-api:9400"],
                 ["covenant-service", "DPS_TOKEN", "the service token DPS accepts (vault)"],
                 ["covenant-service", "DPS_CALLBACK_SECRET", "the callback secret (vault), the same value as DPS's DPS_EVENTS_PUSH_SECRET"],
                 ["DPS", "DPS_DATABASE_URL", "mysql+pymysql://dps_app:&lt;password&gt;@&lt;db host&gt;:3306/cov_monitoring (production refuses anything but MySQL)"],
                 ["DPS", "DPS_AUTH_MODE, DPS_SERVICE_TOKEN_SHA256, DPS_SERVICE_ALLOWED_NETWORKS", "SERVICE_TOKEN; the SHA-256 of CTS's token; covenant-service's addresses"],
                 ["DPS", "DPS_CORE_BASE_URL, DPS_EVENTS_PUSH_PATH, DPS_EVENTS_PUSH_SECRET", "http://&lt;covenant-service&gt;:9310 (direct), /api/v1/dps/callbacks, the secret"],
                 ["DPS", "DPS_ENV, DPS_ROLLOUT_DEFAULT", "prod, ASSISTED (every result waits for a person)"],
                 ["CTS gateway", "security.jwt.strict-validation", "true outside development (in dev mode every CTS route is open without a login)"]],
                [0.17, 0.38, 0.45]),
          PageBreak()]

    # 7 hand-over
    s += [p("7. Hand-over: who does what, in order", H1),
          table([["#", "Who", "What"],
                 ["1", "DBA", "RDS parameter, snapshot, stop covenant-service and DPS; run db/cts-db-update.sql with the dps_app password; check the last result sets (README-DBA.md)."],
                 ["2", "CTS developer", "Either take the integrated app (private repo cts-with-dps), or give COPILOT-PROMPT.md to GitHub Copilot in the office CTS app: 18 new files and 4 edits, proven to give the tested build file for file. Then run its Verify steps."],
                 ["3", "Deployment", "Set the settings of section 6 (secrets from the vault); start DPS (API and workers) from the DPS repo; start CTS."],
                 ["4", "Test", "Run test/cts_integration_test.py against the environment: it must end with 0 failed."],
                 ["5", "Later", "The amendment screen, and the review screen that approves a statement's figures (4.4)."]],
                [0.04, 0.16, 0.8]),
          p("What is in cts-integration/", H2),
          table([["File", "What it is"],
                 ["CTS-DPS-INTEGRATION-GUIDE.pdf", "this guide"],
                 ["COPILOT-PROMPT.md", "the CTS code changes for Copilot, with the flows screen by screen"],
                 ["db/cts-db-update.sql, db/cts-db-rollback.sql, db/README-DBA.md", "the DBA's script, its rollback and the instructions"],
                 ["test/cts_integration_test.py", "the end-to-end test through CTS's own API (every flow, every database row)"],
                 ["test/test-db-script.sh", "the test of the DBA script and its rollback"],
                 ["tools/copilot_prompt.py, tools/integration_guide.py", "rebuild and prove the prompt; rebuild this guide"]],
                [0.42, 0.58])]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GREY)
        canvas.drawString(18 * mm, 10 * mm, "CTS + DPS integration guide - 30 Nov 2026")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"page {doc.page}")
        canvas.restoreState()

    SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                      bottomMargin=16 * mm, title="CTS + DPS integration guide", author="CTS DPS team").build(
        s, onFirstPage=footer, onLaterPages=footer)
    print(OUT)


if __name__ == "__main__":
    build()
