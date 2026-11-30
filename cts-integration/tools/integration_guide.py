"""Build CTS-DPS-INTEGRATION-GUIDE.pdf for the CTS developer: the one DPS API, its answer, every field, and which
call each CTS screen makes (30 Nov 2026).

    python integration_guide.py            # writes ../CTS-DPS-INTEGRATION-GUIDE.pdf

Every field comes from the code: dps/src/dps/api/one_api.py (request, routes), api/jobs.py (answer), feed.py and
callback.py (the callback), app_view.py (the result), errors.py (the error body), and in the CTS app
covenant-service .../dps/ (DpsDocumentController, DpsJobs) and frontend/src/pages/dps/.
"""
# ruff: noqa: E501  (the guide's sentences and table rows are one line each)

from __future__ import annotations

import math
import pathlib

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = pathlib.Path(__file__).resolve().parent.parent / "CTS-DPS-INTEGRATION-GUIDE.pdf"
NAVY, BLUE, TEAL, GREY, LIGHT = (colors.HexColor(c) for c in ("#1F3A5F", "#2F6FB2", "#2E8B7A", "#5B6770", "#EEF3F8"))
AMBER, GREEN_BG, AMBER_BG = colors.HexColor("#B7791F"), colors.HexColor("#E8F5F1"), colors.HexColor("#FFF6E5")
W = A4[0] - 36 * mm

ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Heading1"], textColor=NAVY, fontSize=17, spaceBefore=2, spaceAfter=8)
H2 = ParagraphStyle("H2", parent=ss["Heading2"], textColor=BLUE, fontSize=12.5, spaceBefore=9, spaceAfter=5)
H3 = ParagraphStyle("H3", parent=ss["Heading3"], textColor=NAVY, fontSize=10.5, spaceBefore=7, spaceAfter=3)
BODY = ParagraphStyle("B", parent=ss["BodyText"], fontSize=9.5, leading=13, spaceAfter=4)
SMALL = ParagraphStyle("S", parent=BODY, fontSize=8.3, leading=10.5)
CELL = ParagraphStyle("C", parent=BODY, fontSize=8.1, leading=10.1, spaceAfter=0)
CELLB = ParagraphStyle("CB", parent=CELL, fontName="Helvetica-Bold")
CODE = ParagraphStyle("K", parent=BODY, fontName="Courier", fontSize=7.6, leading=9.4, backColor=LIGHT,
                      borderPadding=5, spaceBefore=3, spaceAfter=8)
NOTE = ParagraphStyle("N", parent=BODY, backColor=AMBER_BG, borderColor=AMBER, borderWidth=0.6, borderPadding=6,
                      spaceBefore=5, spaceAfter=9)
KEY = ParagraphStyle("Y", parent=BODY, fontSize=10.5, leading=14.5, backColor=GREEN_BG, borderColor=TEAL,
                     borderWidth=0.8, borderPadding=8, spaceBefore=4, spaceAfter=10)


def p(text: str, style=BODY) -> Paragraph:
    return Paragraph(text, style)


def code(text: str) -> Paragraph:
    return Paragraph(text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")
                     .replace("  ", "&nbsp;&nbsp;"), CODE)


def table(rows: list[list[str]], widths: list[float], head: bool = True) -> Table:
    data = []
    for i, r in enumerate(rows):
        if head and i == 0:
            data.append([Paragraph(f'<font color="white">{c}</font>', CELLB) for c in r])
        else:
            data.append([Paragraph(c, CELL) for c in r])
    t = Table(data, colWidths=[w * W for w in widths], repeatRows=1 if head else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C5CED6")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
             ("ROWBACKGROUNDS", (0, 1 if head else 0), (-1, -1), [colors.white, LIGHT])]
    if head:
        style.append(("BACKGROUND", (0, 0), (-1, 0), NAVY))
    t.setStyle(TableStyle(style))
    return t


def fields(rows: list[list[str]]) -> Table:
    """A field table: name, type, required, meaning."""
    return table([["Field", "Type", "Required", "Meaning"], *rows], [0.24, 0.13, 0.14, 0.49])


# ---------- diagrams ----------

def _arrow(d: Drawing, x1, y1, x2, y2, color=GREY, dashed=False):
    d.add(Line(x1, y1, x2, y2, strokeColor=color, strokeWidth=1.3, strokeDashArray=[3, 2] if dashed else None))
    a = math.atan2(y2 - y1, x2 - x1)
    h = 6
    d.add(Polygon([x2, y2, x2 - h * math.cos(a - 0.4), y2 - h * math.sin(a - 0.4),
                   x2 - h * math.cos(a + 0.4), y2 - h * math.sin(a + 0.4)], fillColor=color, strokeColor=color))


def sequence(lanes: list[tuple[str, colors.Color]], messages: list[tuple]) -> Drawing:
    """Lanes side by side; each message (from, to, label, kind) is one numbered arrow, top to bottom.
    kind: "call" (solid), "answer" (dashed), "the-one-api" (bold teal), "self" (a step inside one lane)."""
    row = 25
    top = 30
    height = top + row * len(messages) + 12
    d = Drawing(W, height)
    step = W / len(lanes)
    xs = [step * i + step / 2 for i in range(len(lanes))]
    for (name, color), x in zip(lanes, xs, strict=True):
        d.add(Rect(x - step / 2 + 6, height - 24, step - 12, 22, rx=4, ry=4, fillColor=color, strokeColor=color))
        d.add(String(x, height - 16, name, fontName="Helvetica-Bold", fontSize=8.5, fillColor=colors.white,
                     textAnchor="middle"))
        d.add(Line(x, height - 24, x, 4, strokeColor=colors.HexColor("#B8C2CC"), strokeWidth=0.8,
                   strokeDashArray=[2, 2]))
    for n, (a, b, label, kind) in enumerate(messages, 1):
        y = height - top - row * n + 8
        tag = f"{n}  {label}"
        if kind == "self":
            width = stringWidth(tag, "Helvetica", 7.2) + 12
            d.add(Rect(xs[a] - width / 2, y - 6, width, 15, rx=3, ry=3, fillColor=LIGHT,
                       strokeColor=colors.HexColor("#B8C2CC")))
            d.add(String(xs[a], y - 1, tag, fontName="Helvetica", fontSize=7.2, fillColor=NAVY, textAnchor="middle"))
            continue
        color = TEAL if kind == "the-one-api" else GREY
        _arrow(d, xs[a], y, xs[b], y, color, dashed=kind == "answer")
        font = "Helvetica-Bold" if kind == "the-one-api" else "Helvetica"
        mid, width = (xs[a] + xs[b]) / 2, stringWidth(tag, font, 7.4)
        d.add(Rect(mid - width / 2 - 2, y + 2.5, width + 4, 9, fillColor=colors.white, strokeColor=None))
        d.add(String(mid, y + 4, tag, fontName=font, fontSize=7.4, fillColor=TEAL if kind == "the-one-api" else NAVY,
                     textAnchor="middle"))
    return d


def why_diagram() -> Drawing:
    """Browser -> CTS backend -> DPS; the browser never talks to DPS."""
    d = Drawing(W, 120)
    boxes = [(0, "CTS screen", "browser", NAVY), (180, "covenant-service", "CTS's own backend\n(already in CTS)", NAVY),
             (360, "DPS", "the ONE API", TEAL)]
    for x, t, s, c in boxes:
        d.add(Rect(x, 40, 150, 60, rx=6, ry=6, fillColor=c, strokeColor=c))
        d.add(String(x + 75, 82, t, fontName="Helvetica-Bold", fontSize=10, fillColor=colors.white,
                     textAnchor="middle"))
        for i, line in enumerate(s.split("\n")):
            d.add(String(x + 75, 68 - i * 11, line, fontName="Helvetica", fontSize=7.8, fillColor=colors.white,
                         textAnchor="middle"))
    _arrow(d, 150, 78, 180, 78, NAVY)
    d.add(String(165, 104, "CTS endpoints", fontName="Helvetica", fontSize=7, fillColor=NAVY, textAnchor="middle"))
    _arrow(d, 330, 82, 360, 82, TEAL)
    _arrow(d, 360, 62, 330, 62, TEAL, dashed=True)
    d.add(String(345, 104, "1 API + answer", fontName="Helvetica-Bold", fontSize=7, fillColor=TEAL,
                 textAnchor="middle"))
    d.add(Line(75, 30, 75, 18, strokeColor=AMBER, strokeWidth=1))
    d.add(Line(75, 18, 435, 18, strokeColor=AMBER, strokeWidth=1, strokeDashArray=[3, 2]))
    d.add(Line(435, 18, 435, 30, strokeColor=AMBER, strokeWidth=1))
    d.add(String(255, 6, "never directly: the browser has no DPS token, and DPS is on the internal network",
                 fontName="Helvetica-Oblique", fontSize=7.5, fillColor=AMBER, textAnchor="middle"))
    return d


LANES = [("CTS screen", NAVY), ("covenant-service (CTS)", NAVY), ("DPS", TEAL)]


# ---------- the guide ----------

def build() -> None:
    s: list = []

    # cover
    s += [Spacer(1, 28 * mm), p("CTS + DPS", ParagraphStyle("T0", parent=H1, fontSize=30, leading=34)),
          p("Integration guide for the CTS developer", ParagraphStyle("T1", parent=H1, fontSize=18, textColor=BLUE)),
          Spacer(1, 6 * mm),
          p("<b>DPS has ONE API.</b> CTS calls it with a document; DPS reads the document and sends the answer back "
            "to CTS once. This guide shows that API with every field of its request and its response, the answer "
            "DPS sends back, and exactly which call each CTS screen makes.", KEY),
          table([["", ""],
                 ["DPS (public repo)", "github.com/vishwasshinde016-tech/cts-dps, folder <b>cts-integration/</b>: this "
                                       "guide, COPILOT-PROMPT.md (the CTS code changes), db/ (the DBA script), test/"],
                 ["CTS with DPS (private repo)", "github.com/vishwasshinde016-tech/cts-with-dps: the office CTS build with "
                                                 "DPS integrated and tested (all code shown in this guide is in it)"],
                 ["Tested", "30 Nov 2026, through CTS's own API on MySQL 8.4 with office data: 205 passed, 0 failed, 2 "
                            "skipped. DPS test suites on SQLite and MySQL in CI: all passed."]],
                [0.27, 0.73], head=False),
          Spacer(1, 6 * mm),
          table([["Section", "What it answers"],
                 ["1  The integration in one page", "Why one API, and why the screens use CTS endpoints"],
                 ["   Questions and rules", "How many APIs, what is already built, 10 rules: do this, never that"],
                 ["2  The one API: request", "Every header and every field CTS sends"],
                 ["3  The one API: response", "What DPS answers at once, and the errors"],
                 ["4  The answer back (callback)", "What DPS sends to CTS when the document is read, every field"],
                 ["5  The result", "What DPS read: covenants, figures, certificate statuses, ... every field"],
                 ["6  The CTS endpoints the screens use", "Request and response of each, every field"],
                 ["7  Screen by screen", "Which button makes which call, and what the screen shows"],
                 ["8  Database, settings, hand-over", "What the DBA runs, what to configure, who does what"]],
                [0.4, 0.6]),
          PageBreak()]

    # 1
    s += [p("1. The integration in one page", H1),
          p("<b>There is ONE DPS API: <font face='Courier'>POST /dps/v1/documents</font>.</b> CTS calls it with "
            "the file and what it is for. DPS answers at once with a job id, reads the document, and when it is "
            "finished sends its answer back to CTS <b>once</b> (<font face='Courier'>POST /api/v1/dps/callbacks</font> "
            "on CTS). The callback is not a second API to call: it is DPS's answer to the one call. DPS asks CTS "
            "nothing else.", KEY),
          p("Why the screens do not call DPS directly", H2),
          why_diagram(),
          p("The browser never calls DPS. The DPS token and the callback secret must stay on the server, DPS runs "
            "on the internal network, and CTS must check the user and the CP first, like for every other CTS screen. "
            "So each screen calls <b>its own backend</b> (covenant-service), and covenant-service makes the one DPS "
            "call. For this the CTS backend has <b>3 endpoints</b>: they are part of CTS, not DPS APIs, and they are "
            "already written (in the private repo cts-with-dps, and in COPILOT-PROMPT.md)."),
          table([["", "Name", "Who calls it", "Count"],
                 ["DPS", "<b>POST /dps/v1/documents</b>: THE one API", "covenant-service", "<b>1</b>"],
                 ["DPS -> CTS", "POST /api/v1/dps/callbacks: DPS's answer to it, sent once", "DPS", "(the answer)"],
                 ["CTS", "POST .../credit-proposals/{cpId}/dps-documents: upload", "the screen", "3 CTS endpoints, "
                  "used by the screens"],
                 ["CTS", "GET .../credit-proposals/{cpId}/dps-documents: list", "the screen", ""],
                 ["CTS", "GET .../credit-proposals/{cpId}/dps-documents/{jobId}: one", "the screen", ""]],
                [0.12, 0.5, 0.16, 0.22]),
          p("The whole conversation, in order", H2),
          p("Step 9 reads the result from DPS's tables in the one database (dps_job, dps_run): CTS keeps no copy. "
            "Steps 8-9 repeat every few seconds while the state is <i>sent</i>.", SMALL),
          sequence(LANES, [
              (0, 1, "upload: POST .../dps-documents (file, purpose, type)", "call"),
              (1, 2, "THE ONE API: POST /dps/v1/documents", "the-one-api"),
              (2, 1, "202 { jobId, status: QUEUED }", "answer"),
              (1, 0, "202 { id, state: sent }", "answer"),
              (2, 2, "DPS reads the file", "self"),
              (2, 1, "callback: POST /api/v1/dps/callbacks (signed, with the result)", "the-one-api"),
              (1, 2, "202", "answer"),
              (0, 1, "GET .../dps-documents/{jobId} (every few seconds)", "call"),
              (1, 0, "200 { state: needs_review, result: {...} }", "answer")]),
          PageBreak()]

    # 1b questions and rules
    s += [p("Before you start: questions and rules", H1),
          table([["Question", "Answer"],
                 ["How many DPS APIs does CTS call?", "<b>ONE</b>: POST /dps/v1/documents. Nothing else."],
                 ["What is /api/v1/dps/callbacks then?", "It is on <b>CTS</b>, not on DPS. CTS never calls it: <b>DPS</b> calls it, once, to give back the answer of the one API. CTS only receives it (DpsCallbackController, already written)."],
                 ["What are the 3 .../dps-documents endpoints?", "CTS's own backend endpoints for CTS's own screens (DpsDocumentController, already written). They are not DPS APIs. The browser uses them because it must never call DPS."],
                 ["So what do I have to build?", "Nothing new for the one API: the 8 backend classes, the 3 endpoints, the callback and the screens are already written and tested (private repo cts-with-dps, or COPILOT-PROMPT.md for the office copy). You set the settings (section 8) and run the test."],
                 ["Where does the screen get the result?", "From CTS's GET endpoints (section 6), which read DPS's tables in the one database. Not from DPS, and not from the callback body."],
                 ["What is still to build later?", "The amendment screen (7.4) and the screen that approves a statement's figures (7.5)."]],
                [0.32, 0.68]),
          p("Rules: do this, never that", H2),
          table([["#", "Do", "Never", "Why"],
                 ["1", "Call DPS only from covenant-service (DpsClient)", "call DPS from the browser / React", "the DPS token would be in the browser; DPS is on the internal network"],
                 ["2", "Send a new Idempotency-Key for each upload (cts-&lt;uuid&gt;), and the same key when you retry that same upload", "reuse a key for another file or another CP", "a key used for a different request gives 409 IDEMPOTENCY_KEY_REUSED; the same key on a retry returns the same job"],
                 ["3", "Send purpose, and documentType only from the lists in section 2 (or leave it empty)", "invent a documentType, or send AMENDMENT with purpose ONBOARDING", "400 INVALID_INPUT"],
                 ["4", "Treat the 202 as \"received\": show state sent and ask the CTS GET endpoint every few seconds", "wait for the result in the upload call, or expect the result in the 202", "reading takes about a minute; the 202 comes at once"],
                 ["5", "Let DPS call covenant-service directly for the callback (DPS_CORE_BASE_URL = covenant-service:9310)", "point the callback at the gateway", "the gateway asks for a user login, which DPS does not have"],
                 ["6", "Check X-DPS-Signature on every callback; DPS_CALLBACK_SECRET = DPS's DPS_EVENTS_PUSH_SECRET", "accept a callback without checking the signature", "anyone could post a fake result"],
                 ["7", "Read results through the CTS GET endpoints (they read DPS's tables)", "copy DPS's result into CTS tables, or write to dps_* tables", "one copy only; DPS owns its tables"],
                 ["8", "Show warnings (TYPE_MISMATCH, CURRENCY_DIFFERS ...) and needsReview to the person", "apply a covenant or a figure without a person confirming", "every result waits for a person (ASSISTED)"],
                 ["9", "Use the existing \"Confirm and apply\" to apply covenants", "add a DPS call to apply covenants", "DPS never writes CTS's covenants"],
                 ["10", "Let the DBA run db/cts-db-update.sql once, before DPS_ENABLED=true", "add the script to Flyway, or change the dps_* tables by hand", "the script has checks, a rollback and a test; ddl-auto validate needs it"]],
                [0.05, 0.33, 0.29, 0.33]),
          PageBreak()]

    # 2 request
    s += [p("2. The one API: request", H1),
          code("POST {DPS_BASE_URL}/dps/v1/documents\nContent-Type: multipart/form-data\n"
               "Authorization: Bearer <DPS_TOKEN>\nIdempotency-Key: cts-3f2a9c1e-...\nX-User: rm.sharma\n\n"
               "--- part \"file\": the document bytes (file name and content type of the upload)\n"
               "--- part \"request\": application/json\n"
               "{\"purpose\": \"ASSESSMENT\", \"documentType\": \"FINANCIAL_STATEMENT\", \"cpId\": \"CP-1001\",\n"
               " \"clientReference\": \"cts-3f2a9c1e-...\", \"asOfDate\": \"2026-03-31\"}"),
          p("Headers", H3),
          fields([["Authorization", "text", "yes", "Bearer &lt;DPS_TOKEN&gt;: the service token (vault). DPS keeps only its SHA-256."],
                  ["Idempotency-Key", "text", "yes", "unique per upload (CTS: cts-&lt;uuid&gt;). The same key on a retry returns the same job, never a second one."],
                  ["X-User", "text", "no", "the person who uploaded (shown and audited as the uploader)."]]),
          p("Part \"file\"", H3),
          p("The document: PDF, DOCX, XLSX, XLS, CSV, PNG or JPEG, 50 MB at most. DPS checks the content, not only "
            "the name (a .pdf that is not a PDF is refused; macro files are refused)."),
          p("Part \"request\" (JSON): the 5 fields CTS sends", H3),
          fields([["purpose", "text", "yes", "ONBOARDING, AMENDMENT or ASSESSMENT: the screen the upload comes from."],
                  ["documentType", "text", "no", "what the person says the file is: LOAN_AGREEMENT, SANCTION_LETTER (onboarding); AMENDMENT, WAIVER_CONSENT (amendment); FINANCIAL_STATEMENT, COMPLIANCE_CERTIFICATE, STOCK_STATEMENT (assessment). Empty: DPS finds the type."],
                  ["cpId", "text", "yes", "the CP the document belongs to (CP-1001)."],
                  ["clientReference", "text", "yes", "CTS's id for this upload (CTS uses the Idempotency-Key). It comes back in the callback, so CTS knows which upload the answer is for."],
                  ["asOfDate", "date", "no", "the <b>period end</b> the person types on \"Upload statement\" (YYYY-MM-DD), e.g. 2026-03-31 for the statement of the year to March 2026. It becomes the statement's period, and the figures are filed under that date; DPS warns (PERIOD_MISMATCH) when the document shows another period. Empty: DPS reads the period end from the statement's heading and asks a person to check it (warning PERIOD_FROM_DOCUMENT)."]]),
          p("<b>Not in the request, on purpose:</b> the CP's <b>loan currency</b> and its <b>approved covenants</b>. DPS "
            "reads them itself, read-only, from the CTS tables (cov_credit_proposal_cache; cov_applied_covenant + "
            "cov_covenant_master), so there is one source and CTS cannot send a different value by mistake. A request "
            "that carries them is refused (400 VALIDATION_FAILED).", NOTE),
          p("Optional fields: CTS does not send them today", H3),
          fields([["fxRates", "map", "no", "<b>exchange rates</b> for a statement in another currency than the loan: {\"GBP\": 104.2} means 1 GBP = 104.2 of the loan currency (INR). Without it such a statement is read and shown with a CURRENCY_DIFFERS warning, and its figures are not stored. Send it on a second upload once the rate is known."],
                  ["obligorId", "text", "no", "the obligor: DPS also stores the approved figures under the obligor id, for CTS tables keyed by obligor."],
                  ["facilityIds", "list", "no", "the facility the document is for: when an agreement's covenant names no facility and exactly one is sent, DPS links the covenant to it."],
                  ["basis, legalEntity, expectedCurrency, expectedUnits", "text", "no", "what a statement should be (STANDALONE / CONSOLIDATED, the entity, INR, CRORE): DPS warns when the document differs."],
                  ["amendsVersionId", "text", "no", "for an amendment: DPS's version id of the agreement it amends, instead of reading the CP's approved covenants."]]),
          p("What DPS does with purpose + documentType", H3),
          table([["purpose", "documentType", "DPS reads it as", "The result holds"],
                 ["ONBOARDING", "LOAN_AGREEMENT / SANCTION_LETTER", "that type", "covenants"],
                 ["ONBOARDING", "(empty)", "finds the type itself", "covenants"],
                 ["AMENDMENT", "AMENDMENT / WAIVER_CONSENT", "that type", "amendmentChanges"],
                 ["AMENDMENT", "(empty)", "an amendment; a waiver is found and read as one", "amendmentChanges"],
                 ["ASSESSMENT", "FINANCIAL_STATEMENT", "that type", "figures"],
                 ["ASSESSMENT", "COMPLIANCE_CERTIFICATE", "that type", "certificateStatuses"],
                 ["ASSESSMENT", "STOCK_STATEMENT", "that type", "stockStatement and figures"],
                 ["ASSESSMENT", "(empty)", "finds the type itself", "what that type gives"]],
                [0.15, 0.33, 0.3, 0.22]),
          p("A type the person chose is still checked. If the file reads as another type, the result says so "
            "(warning TYPE_MISMATCH and documentProfile.suggestedPurpose) and waits for a person.", SMALL),
          PageBreak()]

    # 3 response
    s += [p("3. The one API: response", H1),
          p("DPS answers <b>at once</b>; it does not wait until the document is read.", BODY),
          code("HTTP 202 Accepted        (200 OK with \"duplicate\": true when this file was already read for this CP)\n"
               "Location: /dps/v1/jobs/7d1c...\n\n"
               "{\"jobId\": \"7d1c0b6e-...\", \"documentVersionId\": \"sha256-9f86d081884c7d65...\",\n"
               " \"status\": \"QUEUED\", \"duplicate\": false, \"clientReference\": \"cts-3f2a9c1e-...\",\n"
               " \"links\": {\"self\": \"/dps/v1/jobs/7d1c...\", \"result\": \"/dps/v1/jobs/7d1c.../result\"}}"),
          fields([["jobId", "text", "always", "DPS's id for this reading. CTS uses it for everything after (the screen's {jobId})."],
                  ["documentVersionId", "text", "always", "the file's id, from its SHA-256: the same bytes are one version."],
                  ["status", "text", "always", "QUEUED for a new job; for a duplicate, the job's current status (RUNNING, DONE, NEEDS_REVIEW ...)."],
                  ["duplicate", "true/false", "always", "true: this file was already read for this CP, or this Idempotency-Key was already used: the same job, no second reading."],
                  ["clientReference", "text", "always", "the clientReference CTS sent."],
                  ["links.self, links.result", "text", "always", "DPS's support URLs for the job and its result."]]),
          p("Errors", H2),
          p("Every error has the same body:"),
          code("{\"code\": \"FILE_TOO_LARGE\", \"message\": \"The file is larger than 50 MB.\",\n"
               " \"details\": {}, \"timestamp\": \"2026-11-30T10:15:02.120Z\"}"),
          table([["HTTP", "code", "When", "What CTS does"],
                 ["400", "VALIDATION_FAILED", "the request JSON is not valid (details.fields says which)", "shows it"],
                 ["400", "INVALID_INPUT", "the documentType does not fit the purpose", "shows it"],
                 ["400", "BASE_REQUIRED", "an amendment for a CP with no approved covenant in CTS", "shows it"],
                 ["400", "EMPTY_FILE / UNSUPPORTED_FORMAT", "an empty file / not a format DPS reads", "shows it"],
                 ["413", "FILE_TOO_LARGE", "over 50 MB", "shows it"],
                 ["422", "FILE_REFUSED", "the content is not its type, or a macro file (details.reason)", "shows it"],
                 ["401", "UNAUTHORIZED", "wrong token, or a caller outside DPS_SERVICE_ALLOWED_NETWORKS", "configuration"],
                 ["409", "IDEMPOTENCY_KEY_REUSED", "the same key with a different request", "never happens: one key per upload"],
                 ["429", "USER_QUEUE_FULL / QUEUE_FULL", "too many documents waiting; header Retry-After", "shows it; try later"],
                 ["502-504", "BUSY_RETRY (503)", "DPS busy or restarting", "sends the same request again, twice at most"]],
                [0.1, 0.27, 0.38, 0.25]),
          p("covenant-service passes DPS's refusal to the screen as <b>DPS_REFUSED</b> with DPS's status and message. "
            "Its own checks before calling DPS give INVALID_PURPOSE, INVALID_DOCUMENT_TYPE, EMPTY_FILE (400) and "
            "FILE_TOO_LARGE (413).", SMALL),
          PageBreak()]

    # 4 callback
    s += [p("4. The answer back: the callback (DPS -> CTS)", H1),
          p("When DPS has read the document it calls covenant-service <b>once</b>. Direct, not through the gateway. "
            "covenant-service only checks the signature and answers 202; the screens read the result from the "
            "database (section 6)."),
          code("POST {DPS_CORE_BASE_URL}/api/v1/dps/callbacks\nContent-Type: application/json\n"
               "X-DPS-Signature: sha256=5d41402abc4b2a76b9719d911017c592...\n\n"
               "{\"events\": [{\n"
               "  \"eventId\": \"0b8e...\", \"seq\": 42, \"type\": \"dps.extraction.needs_review\",\n"
               "  \"occurredAt\": \"2026-11-30T10:16:40.513Z\", \"tenantId\": \"default\", \"correlationId\": \"...\",\n"
               "  \"jobId\": \"7d1c0b6e-...\", \"documentVersionId\": \"sha256-9f86...\", \"schema\": \"dps.event/1.0\",\n"
               "  \"payload\": {\"clientReference\": \"cts-3f2a9c1e-...\", \"resultUrl\": \"/dps/v1/jobs/7d1c.../result\",\n"
               "              \"pipelineVersion\": \"...\", \"schemaVersion\": \"1.0\",\n"
               "              \"result\": { ... the result, section 5 ... }}\n}]}"),
          p("Header", H3),
          fields([["X-DPS-Signature", "text", "yes", "sha256=&lt;hex HMAC-SHA256 of the exact body bytes, key DPS_EVENTS_PUSH_SECRET&gt;. CTS recomputes it with DPS_CALLBACK_SECRET (the same value) and compares in constant time."]]),
          p("Each event", H3),
          fields([["eventId", "text", "yes", "unique: a receiver that sees one twice skips it (delivery is at least once)."],
                  ["seq", "number", "yes", "the order: events come oldest first."],
                  ["type", "text", "yes", "what happened (table below)."],
                  ["occurredAt", "date-time", "yes", "when, UTC."],
                  ["jobId", "text", "yes", "the jobId of the one API's response."],
                  ["documentVersionId", "text", "yes", "the file's id."],
                  ["tenantId, correlationId, schema", "text", "yes", "default; the request's trace id; dps.event/1.0."],
                  ["payload.clientReference", "text", "yes", "the clientReference CTS sent: which upload this is."],
                  ["payload.result", "object", "done / needs review", "what DPS read (section 5)."],
                  ["payload.resultUrl", "text", "done / needs review", "DPS's support URL of the result."],
                  ["payload.errorCode, payload.message", "text", "failed", "why it could not be read (e.g. ENCRYPTED: a PDF with a password)."],
                  ["payload.resultError", "text", "rarely", "RESULT_UNAVAILABLE: the result could not be put in the callback; it is in the database."]]),
          Spacer(1, 8),
          table([["type", "Means", "What the screen shows"],
                 ["dps.extraction.completed", "read; nothing for a person to check", "done"],
                 ["dps.extraction.needs_review", "read; a person should check (in production: every result)", "needs_review"],
                 ["dps.job.failed / dps.job.dead", "could not be read (errorCode, message)", "failed, with the reason"],
                 ["dps.job.cancelled", "cancelled", "failed"],
                 ["dps.job.retry_wait, dps.job.moved", "progress only (a retry, a bigger worker): CTS may ignore them", "still sent"]],
                [0.33, 0.45, 0.22]),
          p("Response from CTS", H3),
          table([["HTTP", "When", "What DPS does"],
                 ["202", "the signature is right", "moves on to the next events"],
                 ["401", "no signature, or a wrong one", "keeps the events and tries again every 30 s; alert"],
                 ["no answer / 5xx", "CTS down", "tries again every 30 s until CTS answers (nothing is lost)"]],
                [0.15, 0.4, 0.45]),
          PageBreak()]

    # 5 result
    s += [p("5. The result (dps.app-result/1.0)", H1),
          p("The same object is in the callback (payload.result) and in the CTS endpoints' response (result). Every "
            "item carries its <b>evidence</b> and says whether a person must check it."),
          code("{\"schema\": \"dps.app-result/1.0\", \"jobId\": \"7d1c...\", \"status\": \"NEEDS_REVIEW\",\n"
               " \"documentProfile\": {\"documentType\": \"COMPLIANCE_CERTIFICATE\", \"suggestedPurpose\": null, ...},\n"
               " \"covenants\": [], \"amendmentChanges\": [], \"figures\": [], \"stockStatement\": null,\n"
               " \"certificateStatuses\": [{\"fieldId\": \"f-21\", \"covenant\": \"DSCR\", \"figure\": \"1.45\",\n"
               "    \"declared\": \"COMPLIED\", \"confidence\": 0.92, \"needsReview\": false,\n"
               "    \"evidence\": {\"page\": 1, \"quote\": \"DSCR 1.45 (required 1.20): complied\", \"readBy\": \"RULES\"}}],\n"
               " \"scheduleTerms\": [], \"agreementTerms\": [], \"effectiveDate\": null, \"warnings\": []}"),
          p("Top level", H3),
          fields([["schema, jobId", "text", "yes", "dps.app-result/1.0; the job."],
                  ["status", "text", "yes", "DONE or NEEDS_REVIEW."],
                  ["documentProfile", "object", "yes", "what the document is (below)."],
                  ["covenants", "list", "yes", "agreement / sanction letter: the covenants (below). Empty for others."],
                  ["amendmentChanges, effectiveDate", "list, date", "yes", "amendment / waiver: the changes (below)."],
                  ["figures", "list", "yes", "statement or stock statement: the line items (below)."],
                  ["certificateStatuses", "list", "yes", "certificate: what it declared per covenant (below)."],
                  ["stockStatement", "object", "yes", "stock statement: stock, receivables, drawing power (below); else null."],
                  ["scheduleTerms, agreementTerms", "list", "yes", "agreement: reporting duties and key terms (amount, dates)."],
                  ["warnings", "list", "yes", "{code, message, fieldId}: plain-English message, e.g. TYPE_MISMATCH, CURRENCY_DIFFERS."]]),
          p("documentProfile", H3),
          fields([["documentType", "text", "yes", "what the document really is (LOAN_AGREEMENT ... STOCK_STATEMENT, OTHER)."],
                  ["suggestedPurpose", "text", "no", "set when it was sent from the wrong screen: the screen where it belongs."],
                  ["typeConfidence, legibility", "number, text", "no", "0-1; GOOD / PARTIAL / POOR."],
                  ["reportingPeriod, currency, units", "object, text", "no", "{from, to}; INR; CRORE ..."],
                  ["keyPages, identifiers, facilityCandidates", "lists", "no", "the pages that matter; ids found (with evidence); facility ids."],
                  ["signatureStatus, issuer", "text", "no", "SIGNED / UNKNOWN; who issued it."],
                  ["missingRequiredFields", "list", "no", "what this kind of document usually shows but was not found."]]),
          p("Common to every item (covenants, changes, figures, certificate statuses)", H3),
          fields([["fieldId", "text", "yes", "the item's id."],
                  ["confidence", "number", "yes", "0-1 (null: a person must check)."],
                  ["needsReview", "true/false", "yes", "true: a person must check this item."],
                  ["evidence", "object", "yes", "{page, quote, sheet, cell, readBy}: readBy is RULES, AI, RULES_AND_AI or PERSON."]]),
          PageBreak(),
          p("covenants (agreement, sanction letter)", H3),
          fields([["name", "text", "yes", "short name a person reads (Debt Service Coverage Ratio)."],
                  ["category", "text", "yes", "FINANCIAL or NON_FINANCIAL."],
                  ["expression", "text", "yes", "financial: the test (DSCR >= 1.30); non-financial: the quote."],
                  ["frequency, cron", "text", "no", "CTS Frequency (MONTHLY, QUARTERLY, YEARLY, CUSTOM); half-yearly is CUSTOM with cron 0 0 2 1 1,7 ?."],
                  ["startDate", "date", "no", "first test date."],
                  ["possible", "true/false", "yes", "true: maybe a covenant; a person decides."]]),
          p("amendmentChanges (amendment, waiver)", H3),
          fields([["appliedCovenantId", "text", "no", "the CTS applied covenant it changes (cov_applied_covenant.id)."],
                  ["name, description", "text", "yes", "the covenant; what changes, in plain words."],
                  ["change", "text", "yes", "THRESHOLD_CHANGED, DEFINITION_CHANGED, ADDED, REMOVED, WAIVED, SCHEDULE_CHANGED."],
                  ["from, to", "text", "no", "the test before and after (DSCR >= 1.20 -> DSCR >= 1.30)."],
                  ["effectiveDate", "date", "no", "from when."]]),
          p("figures (financial statement, stock statement)", H3),
          fields([["key", "text", "yes", "the line (EBITDA, TOTAL_DEBT, REVENUE ...)."],
                  ["label", "text", "no", "the line as printed."],
                  ["value, unit", "number, text", "yes", "the amount and its unit (INR_CRORE)."],
                  ["asOfDate, basis", "date, text", "no", "the period end; STANDALONE / CONSOLIDATED."]]),
          p("certificateStatuses (compliance certificate)", H3),
          fields([["covenant", "text", "yes", "the covenant the certificate speaks of."],
                  ["figure", "text", "no", "the figure it states (1.45)."],
                  ["declared", "text", "yes", "COMPLIED, BREACHED or NOT_STATED."],
                  ["measureKey", "text", "no", "reserved (null)."]]),
          p("stockStatement (stock statement)", H3),
          fields([["asOfDate, currency, units", "date, text", "no", "the statement's date, currency and scale."],
                  ["rawMaterials, workInProgress, finishedGoods, stockInTransit, totalStock", "item", "no", "each {value + the common fields}."],
                  ["receivablesUpTo90Days, receivablesOver90Days, receivablesTotal, tradeCreditors", "item", "no", "each {value + the common fields}."],
                  ["marginStockPct, marginReceivablesPct, drawingPower, sanctionedLimit, outstanding, dpShortfall", "item", "no", "each {value + the common fields}."]]),
          PageBreak()]

    # 6 CTS endpoints
    s += [p("6. The CTS endpoints the screens use", H1),
          p("These 3 endpoints belong to CTS (covenant-service, class DpsDocumentController). They go through the "
            "gateway with the user's login, like every CTS API. They exist so that the screen never talks to DPS."),
          p("6.1 Upload: POST /api/v1/credit-proposals/{cpId}/dps-documents", H2),
          code("POST /api/v1/credit-proposals/CP-1001/dps-documents      multipart/form-data (user's login)\n"
               "file=<the file>  purpose=ASSESSMENT  documentType=FINANCIAL_STATEMENT  asOfDate=2026-03-31"),
          fields([["file", "file", "yes", "the document."],
                  ["purpose", "text", "yes", "ONBOARDING, AMENDMENT or ASSESSMENT."],
                  ["documentType", "text", "no", "as in the DPS request; empty: DPS finds it."],
                  ["asOfDate", "date", "no", "the period end (YYYY-MM-DD)."]]),
          p("covenant-service checks these, makes the one DPS call (section 2) with cpId, a new clientReference and "
            "the user, and answers <b>202</b> with the document's view (below; state <i>sent</i>)."),
          p("6.2 List: GET /api/v1/credit-proposals/{cpId}/dps-documents", H2),
          p("The CP's documents sent to DPS, newest first (200 at most): a list of views."),
          p("6.3 One: GET /api/v1/credit-proposals/{cpId}/dps-documents/{jobId}", H2),
          p("One view; 404 NOT_FOUND when this jobId is not an upload of this CP. The screen calls it every few "
            "seconds while the state is <i>sent</i>."),
          p("The view (response of all 3)", H3),
          code("{\"id\": \"7d1c0b6e-...\", \"cpId\": \"CP-1001\", \"purpose\": \"ASSESSMENT\",\n"
               " \"documentType\": \"FINANCIAL_STATEMENT\", \"fileName\": \"fs-mar-2026.pdf\", \"state\": \"needs_review\",\n"
               " \"dpsJobId\": \"7d1c0b6e-...\", \"error\": null, \"uploadedBy\": \"rm.sharma\",\n"
               " \"uploadedAt\": \"2026-11-30T10:15:02Z\", \"updatedAt\": \"2026-11-30T10:16:40Z\",\n"
               " \"result\": { ... the result, section 5 ... }}"),
          fields([["id, dpsJobId", "text", "yes", "DPS's jobId (the same value twice)."],
                  ["cpId, purpose, documentType", "text", "yes", "what was sent (documentType null: DPS was asked to find it)."],
                  ["fileName, uploadedBy, uploadedAt, updatedAt", "text, date-time", "yes", "the file; who sent it; when; last change."],
                  ["state", "text", "yes", "<b>sent</b> (DPS is reading), <b>needs_review</b> (read, a person should check), <b>done</b>, <b>failed</b>."],
                  ["error", "text", "failed", "why it could not be read (code: message)."],
                  ["result", "object", "done / needs review", "the result (section 5); null while sent or failed."]]),
          p("Where the view comes from: covenant-service (class DpsJobs) reads dps_job, its latest dps_run "
            "(app_result_json) and cov_document_upload in the one database. No copy is kept in CTS.", SMALL),
          PageBreak()]

    # 7 screens
    s += [p("7. Screen by screen", H1),
          p("Each screen makes the same calls: the CTS upload endpoint, then the CTS read endpoint. covenant-service "
            "makes the one DPS call in between. What differs is the button, purpose and documentType, and which part "
            "of the result the screen shows.")]

    def screen(title: str, where: str, sent: str, seq: list[tuple], shows: list[list[str]], extra: str = "") -> list:
        block = [p(title, H2), p(f"<b>Where:</b> {where}"), p(f"<b>Sent:</b> {sent}"), sequence(LANES, seq),
                 table([["The screen shows", "From the result"], *shows], [0.45, 0.55])]
        if extra:
            block.append(p(extra, SMALL))
        return [KeepTogether(block), Spacer(1, 6)]

    upload_seq = [(0, 1, "POST .../CP-1001/dps-documents", "call"),
                  (1, 2, "THE ONE API: POST /dps/v1/documents", "the-one-api"),
                  (2, 1, "202 { jobId }", "answer"), (1, 0, "202 { state: sent }", "answer"),
                  (2, 1, "callback (signed)", "the-one-api"),
                  (0, 1, "GET .../dps-documents/{jobId}", "call"), (1, 0, "200 { state, result }", "answer")]

    s += screen("7.1 Onboarding: \"Upload agreement\"",
                "Covenant Onboarding, choose a CP: button <b>Upload agreement</b> next to "
                "\"Add custom covenant\". A dialog: the file, and Type (Loan agreement, Sanction letter, or Let DPS decide).",
                "purpose=ONBOARDING, documentType=LOAN_AGREEMENT or SANCTION_LETTER (or empty).",
                upload_seq,
                [["a grid row for each covenant that is in the CTS library (matched by name, or by measure and direction, "
                  "libraryMatch.ts): the agreement's value beside the library's value, buttons \"Use agreement value\" / "
                  "\"Use library value\"; unticked until the person ticks it", "covenants[]: name, category, expression, frequency, cron, startDate"],
                 ["\"Not in the library\" list, each with \"Add as custom\" (opens the existing custom-covenant form prefilled)", "covenants[] with no library match"],
                 ["\"This looks like a ...\" when the file is not an agreement", "documentProfile.documentType, suggestedPurpose, warnings TYPE_MISMATCH"],
                 ["page and quote for each covenant", "evidence.page, evidence.quote"]],
                "Nothing is applied to the CP until the person presses the existing \"Confirm and apply\" (CTS's own API, unchanged).")

    s += screen("7.2 Assessment: \"Upload statement\"",
                "Monitoring, Assess CP: button <b>Upload statement</b> next to \"Cycle history\". A dialog: the file, Type "
                "(Financial statement, Stock statement, Compliance certificate, or Let DPS decide) and Period end.",
                "purpose=ASSESSMENT, documentType=FINANCIAL_STATEMENT, STOCK_STATEMENT or COMPLIANCE_CERTIFICATE (or empty), asOfDate.",
                upload_seq,
                [["box \"Documents read by DPS\": one row per document (type, file, state, date) with \"View\"", "the list endpoint (6.2): documentProfile.documentType, state"],
                 ["\"View\": the figures, or the certificate statuses, or the stock lines, each with page and quote", "figures[], certificateStatuses[], stockStatement"],
                 ["warnings in plain English (another currency, wrong document ...)", "warnings[].message"]],
                "A statement in another currency than the loan is read and shown with a CURRENCY_DIFFERS warning; its figures are not stored until an FX rate is given.")

    s += screen("7.3 Assessment: the existing \"Upload certificate\"",
                "Monitoring, Assess CP, compliance certificate panel: the existing button <b>Upload certificate</b>.",
                "the certificate is stored in CTS exactly as before (CTS's own API, unchanged), and also sent with "
                "purpose=ASSESSMENT, documentType=COMPLIANCE_CERTIFICATE.",
                upload_seq,
                [["under each covenant's status: \"Certificate: complied (1.45)\" or \"breached\"", "certificateStatuses[]: covenant, declared, figure"],
                 ["the certificate in \"Documents read by DPS\"", "the list endpoint (6.2)"]])

    s += [KeepTogether([
        p("7.4 Amendment and waiver (the CTS screen comes later)", H2),
        p("<b>Sent:</b> purpose=AMENDMENT, documentType=AMENDMENT or WAIVER_CONSENT (or empty). The same calls as above. "
          "DPS reads the CP's approved covenants itself (cov_applied_covenant + cov_covenant_master) and answers with "
          "<b>amendmentChanges[]</b>: appliedCovenantId, change, from, to, effectiveDate. The DPS side is ready and "
          "tested; the CTS screen with its button is planned for later."),
        p("7.5 Approving a statement's figures (the CTS screen comes later)", H2),
        p("A statement's figures are stored for CTS (cov_staging_value, under DPS's own 2 data sources) only after a "
          "person approved them. That is DPS's review call, <font face='Courier'>POST /dps/v1/jobs/{jobId}/review</font> "
          "(or /close), which covenant-service will make from the review screen the CTS developer builds with the "
          "assessment flow. It is not needed for the screens above; DPS's side is ready and tested.", NOTE)])]

    s += [p("7.6 What happens when ...", H2),
          table([["Case", "What happens"],
                 ["the wrong file on the wrong screen", "read as what it really is: warning TYPE_MISMATCH, suggestedPurpose; waits for a person"],
                 ["the same file twice for the same CP", "the same job comes back (duplicate: true); no second reading"],
                 ["DPS busy or restarting", "covenant-service sends the same request again on 502-504, twice at most (same Idempotency-Key)"],
                 ["covenant-service down when DPS finishes", "DPS tries the callback again every 30 s; nothing is lost"],
                 ["a scan or a photo", "read page by page as images"],
                 ["a damaged, encrypted or macro file", "refused at upload (FILE_REFUSED), or the state becomes failed with the reason"]],
                [0.35, 0.65]),
          PageBreak()]

    # 8
    s += [p("8. Database, settings, hand-over", H1),
          p("Database", H2),
          p("The DBA runs one script once: <b>db/cts-db-update.sql</b> (instructions db/README-DBA.md; undo "
            "db/cts-db-rollback.sql). It only adds: 7 dps_* tables, dps_ columns on cov_document_upload, "
            "cov_staging_value and cov_ops_audit, triggers, 3 inactive data-source rows, and the login dps_app. No "
            "CTS column, constraint or row is changed or dropped. DPS reads 3 CTS tables, read-only "
            "(cov_applied_covenant, cov_covenant_master, cov_credit_proposal_cache), and writes only its own rows."),
          p("Settings", H2),
          table([["Where", "Setting", "Value"],
                 ["covenant-service", "DPS_ENABLED", "true"],
                 ["covenant-service", "DPS_BASE_URL", "DPS's address, e.g. http://dps-api:9400"],
                 ["covenant-service", "DPS_TOKEN", "the service token (vault)"],
                 ["covenant-service", "DPS_CALLBACK_SECRET", "the callback secret (vault) = DPS's DPS_EVENTS_PUSH_SECRET"],
                 ["DPS", "DPS_DATABASE_URL", "mysql+pymysql://dps_app:&lt;password&gt;@&lt;db host&gt;:3306/cov_monitoring"],
                 ["DPS", "DPS_AUTH_MODE / DPS_SERVICE_TOKEN_SHA256 / DPS_SERVICE_ALLOWED_NETWORKS", "SERVICE_TOKEN / SHA-256 of DPS_TOKEN / covenant-service's addresses"],
                 ["DPS", "DPS_CORE_BASE_URL / DPS_EVENTS_PUSH_PATH / DPS_EVENTS_PUSH_SECRET", "http://&lt;covenant-service&gt;:9310 / /api/v1/dps/callbacks / the secret"],
                 ["DPS", "DPS_ENV / DPS_ROLLOUT_DEFAULT", "prod / ASSISTED (every result waits for a person)"],
                 ["CTS gateway", "security.jwt.strict-validation", "true outside development"]],
                [0.17, 0.45, 0.38]),
          p("Hand-over, in order", H2),
          table([["#", "Who", "What"],
                 ["1", "DBA", "Run db/cts-db-update.sql once (README-DBA.md: RDS setting, snapshot, password, checks)."],
                 ["2", "CTS developer", "Take the integrated app (private repo cts-with-dps), or give COPILOT-PROMPT.md to GitHub Copilot in the office CTS app (18 new files, 4 edits; proven to give the tested build). Run its Verify steps."],
                 ["3", "Deployment", "Set the settings above; start DPS (API and workers) from the DPS repo; start CTS."],
                 ["4", "Test", "Run test/cts_integration_test.py against it: it must end with 0 failed."],
                 ["5", "Later", "The amendment screen (7.4) and the figures review screen (7.5)."]],
                [0.04, 0.16, 0.8])]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GREY)
        canvas.drawString(18 * mm, 10 * mm, "CTS + DPS integration guide - one API - 30 Nov 2026")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"page {doc.page}")
        canvas.restoreState()

    SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=15 * mm,
                      bottomMargin=16 * mm, title="CTS + DPS integration guide", author="CTS DPS team").build(
        s, onFirstPage=footer, onLaterPages=footer)
    print(OUT)


if __name__ == "__main__":
    build()
