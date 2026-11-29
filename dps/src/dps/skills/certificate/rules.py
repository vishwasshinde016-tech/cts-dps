"""certificate pack rules: certified figure and declared compliance per covenant, signatory, designation, date and
UDIN. Figures are returned beside the statement figures; Spring compares them (DPS gives no verdict)."""

from __future__ import annotations

import re
from datetime import date

from dps.analyze.identify import UDIN, udin_valid
from dps.extraction.agreement import _best_metric
from dps.skills.common import amount, issue, make_field

PACK = "certificate"
FIGURE = re.compile(r"(?<![\w.])(\d{1,6}(?:,\d{2,3})*(?:\.\d+)?)\s*(x|times|%)?(?![\w.])", re.I)
# "No" counts only as the last word of a row (a Yes/No status column): "Covenant No. 4 ... Complied" is complied
# (CTS review, 23 Nov 2026: the "No" of "No." read every such row as a breach).
COMPLIED = re.compile(r"\b(not\s+complied|non[\s-]*compli\w*|breach(ed)?|not\s+met|no(?=\W*$))\b|"
                      r"\b(complied|compliant|in\s+compliance|met|yes|satisfied)\b", re.I)
# "BREACHED (see 3)", "(refer note 4)", "(para 2.1)": a pointer to another part, not a figure.
POINTER = re.compile(r"\(\s*(?:see|refer(?:\s+to)?|note|para(?:graph)?|section|clause|annex(?:ure)?)\b[^)]{0,20}\)",
                     re.I)
DESIGNATION = re.compile(r"\b(partner|proprietor|director|managing\s+director|chief\s+financial\s+officer|cfo|"
                         r"company\s+secretary|authori[sz]ed\s+signatory)\b", re.I)
NAME_LINE = re.compile(r"^\s*(?:(?i:name)\s*[:\-]\s*|\(?\s*(?i:ca\.?|mr\.?|ms\.?|shri)\s+)"
                       r"([A-Z][A-Za-z.\s]{2,60}?)\s*\)?\s*$", re.M)
DATE = re.compile(r"\bdate[d]?\s*[:\-]?\s*(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b", re.I)
UNITS = {"x": "TIMES", "times": "TIMES", "%": "PERCENT"}
# A certificate written as a sentence lists several ratios on one line: "the Historic DSCR was 2.22; (ii) the
# Projected DSCR was 1.98; and (iii) the Loan Life Cover Ratio as 9.05 : 1" (Herefordshire, bulk run of 22 Nov 2026:
# the DSCR was read as 9.05). Each listed item keeps its own number; a table row has no such separators.
_ITEMS = re.compile(r";|\(\s*(?:[ivx]{1,4}|[a-h])\s*\)")
_TO_ONE = re.compile(r"(\d+(?:\.\d+)?)\s*:\s*1(?:\.0+)?(?![\d.])")  # "9.05 : 1" is 9.05
# A number right after these words is the covenant's required level, not the certified figure: "DSCR: 1.45 times
# (required not less than 1.20 times) - Complied" certifies 1.45 (UI test, 29 Nov 2026: 1.20 was read).
_REQUIRED = re.compile(r"(?:required|requirement|threshold|covenant(?:ed)?\s+level|limit|minimum|maximum|min\.?|max\.?|"
                       r"not\s+(?:less|more|lower|higher|greater)\s+than|at\s+(?:least|most)|(?:<|>)=?|≥|≤)"
                       r"(?:\s+(?:of|is|was|being))?\W{0,3}$",
                       re.I)


def _segments(line: str) -> list[str]:
    return [s for s in _ITEMS.split(line) if s.strip()]


def _signed(pages: list[dict]) -> dict:
    out = {"signatory": None, "designation": None, "signedOn": None, "udin": None}
    for p in reversed(pages):
        text = p.get("text") or ""
        if out["udin"] is None:
            m = UDIN.search(text)
            if m and udin_valid(m.group(1).upper()):
                out["udin"] = m.group(1).upper()
        if out["designation"] is None and (m := DESIGNATION.search(text)):
            out["designation"] = m.group(1).title()
        if out["signatory"] is None and (m := NAME_LINE.search(text)):
            out["signatory"] = m.group(1).strip()
        if out["signedOn"] is None and (m := DATE.search(text)):
            try:
                out["signedOn"] = date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
            except ValueError:
                pass
    return out


def rules(pages: list[dict], ctx: dict) -> list[dict]:
    signed = _signed(pages)
    out = []
    seen = set()
    for p in pages:
        lines = [s for whole in (p.get("text") or "").splitlines() for s in _segments(_TO_ONE.sub(r"\1", whole))]
        for whole_line in lines:
            line = POINTER.sub(" ", whole_line)
            metric = _best_metric(line)
            if not metric or metric in seen:
                continue
            figures = [m for m in FIGURE.finditer(line) if not re.fullmatch(r"(19|20)\d\d", m.group(1))
                       and not _REQUIRED.search(line[max(0, m.start() - 30):m.start()])]
            if not figures:
                continue
            fig = figures[-1]
            # The certified (actual) figure is the last number on the line that is not a stated required level.
            declared = None
            c = COMPLIED.search(line[fig.end():]) or COMPLIED.search(line)
            if c:
                declared = c.group(3) is not None
            seen.add(metric)
            unit = UNITS.get((fig.group(2) or "").lower())
            value = {"covenant": metric, "figure": amount(fig.group(1)), "unit": unit,
                     "declaredCompliant": declared, **signed}
            issues = [] if declared is not None else [issue("NO_DECLARATION", "no complied / not complied wording")]
            f = make_field(PACK, pages, "CERTIFIED_FIGURE", metric, value, p["no"], whole_line.strip(),
                           confidence=0.85 if declared is not None else 0.6, issues=issues)
            if issues:
                f["status"] = "NEEDS_REVIEW"
            out.append(f)
    return out


def checks(fields: list[dict], ctx: dict) -> list[dict]:
    warnings = []
    if fields and not any(f["value"].get("udin") for f in fields):
        warnings.append(issue("UDIN_MISSING", "no valid UDIN on the certificate"))
    if fields and not any(f["value"].get("signatory") for f in fields):
        warnings.append(issue("SIGNATORY_MISSING", "signatory name not read"))
    if not fields:
        warnings.append(issue("NOTHING_FOUND", "no certified covenant figures found"))
    return warnings
