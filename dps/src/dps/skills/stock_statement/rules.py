"""stock_statement pack: the amounts of a stock and book-debt statement, and the drawing-power arithmetic.

Each amount is kept as printed (no scaling): value.unit says the currency and scale ("INR_LAKH"), a margin is
"PERCENT". Nothing is computed into a field; the checks only warn when the printed figures do not add up.
"""

from __future__ import annotations

import calendar
import re
from datetime import date

from dps.skills.common import amount, issue, make_field

PACK = "stock_statement"
GROUP = "STATEMENT_LINE"
# Most specific first: "Debtors over 90 days" must not be read as total debtors.
KEYS: list[tuple[str, re.Pattern]] = [(k, re.compile(p, re.I)) for k, p in (
    ("RECEIVABLES_OVER_90_DAYS", r"(debtors?|receivables?|book\s+debts?).*?(more\s+than|above|over|beyond|exceeding|"
                                 r">)\s*90\s*days|(debtors?|receivables?|book\s+debts?).*?90\s*days\s*(and\s+)?(above|"
                                 r"over|more)"),
    ("RECEIVABLES_UPTO_90_DAYS", r"(debtors?|receivables?|book\s+debts?).*?(up\s*to|upto|less\s+than|below|within|"
                                 r"not\s+exceeding|<=?|0\s*-\s*)\s*90\s*days"),
    ("RECEIVABLES_TOTAL", r"total\s+(sundry\s+)?(debtors?|receivables?|book\s+debts?)|"
                          r"^\W*(sundry\s+)?(debtors?|receivables?|book\s+debts?)\W*$"),
    ("MARGIN_RECEIVABLES_PCT", r"margin.*(debtors?|receivables?|book\s+debts?)"),
    ("MARGIN_STOCK_PCT", r"margin.*(stocks?|inventor(y|ies))"),
    ("DP_SHORTFALL", r"short\s*fall|excess\s+(drawings?|utili[sz]ation)"),
    ("DRAWING_POWER", r"drawing\s+power|^\W*d\.?\s*p\.?\W*$"),
    ("SANCTIONED_LIMIT", r"sanction(ed)?\s+limit|limit\s+sanctioned|^\W*(cc|cash\s+credit)?\s*limit\W*$"),
    ("OUTSTANDING", r"outstanding|utili[sz]ed|balance\s+in\s+(the\s+)?(cc|cash\s+credit)"),
    ("TRADE_CREDITORS", r"(sundry|trade)\s+creditors|creditors\s+for\s+(goods|purchases?)|trade\s+payables|"
                        r"^\W*(less\W*)?creditors\W*$"),
    ("STOCK_IN_TRANSIT", r"in[\s-]+transit"),
    ("RAW_MATERIALS", r"raw\s+materials?|^\W*r\.?\s*m\.?\W*$"),
    ("WORK_IN_PROGRESS", r"work[\s-]*in[\s-]*(progress|process)|\bw\.?i\.?p\b|semi[\s-]*finished"),
    ("FINISHED_GOODS", r"finished\s+goods|^\W*f\.?\s*g\.?\W*$"),
    ("TOTAL_STOCK", r"total\s+(of\s+)?(stocks?|inventor(y|ies))|^\W*(stocks?|inventor(y|ies))\s+total\W*$"),
)]
MARGINS = ("MARGIN_STOCK_PCT", "MARGIN_RECEIVABLES_PCT")
# The last number on the line is the amount; a "(1,234.50)" is negative. Years and "90 days" are labels.
NUMBER = re.compile(r"(\(?-?\d{1,3}(?:,\d{2,3})*(?:\.\d+)?\)?|\(?-?\d+(?:\.\d+)?\)?)\s*(%)?")
SCALE = [(re.compile(r"\b(crores?|cr\.?)\b", re.I), "CRORE"), (re.compile(r"\b(lakhs?|lacs?)\b", re.I), "LAKH"),
         (re.compile(r"\b(thousands?|'000)\b", re.I), "THOUSAND"), (re.compile(r"\b(millions?|mn)\b", re.I), "MILLION")]
RUPEE = re.compile(r"₹|\brs\.?(?=\s|\d|$)|\binr\b|\brupees?\b", re.I)
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m} | {
    m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
AS_ON = re.compile(r"\b(?:as\s+(?:on|at)|dated?|for\s+the\s+period\s+ended?|ended?)\s*:?\s*(\d{1,2})[./-](\d{1,2})"
                   r"[./-](\d{4})\b", re.I)
MONTH_OF = re.compile(r"\b(?:month\s+of|month\s+ended?|for)\s*:?\s*([A-Za-z]{3,9})[\s,'-]*(\d{4})\b", re.I)
TOLERANCE = 0.01  # 1 %: printed statements round each line


def _as_of(text: str) -> str | None:
    if m := AS_ON.search(text):
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            return None
    for m in MONTH_OF.finditer(text):
        month = MONTHS.get(m.group(1).lower())
        if month:
            year = int(m.group(2))
            return date(year, month, calendar.monthrange(year, month)[1]).isoformat()
    return None


def _money(text: str, ctx: dict) -> tuple[str | None, str | None]:
    currency = "INR" if RUPEE.search(text) else ctx.get("expectedCurrency")
    scale = next((s for pattern, s in SCALE if pattern.search(text)), None) or ctx.get("expectedUnits")
    return currency, scale


def _amount(raw: str) -> float | None:
    negative = raw.startswith("(") and raw.endswith(")")
    value = amount(raw.strip("()"))
    return -value if negative and value is not None else value


def _split(line: str) -> tuple[str, float | None, bool]:
    """(label, amount, is_percent) of one row: the amount is the last number after the label words."""
    found = [m for m in NUMBER.finditer(line) if re.search(r"\d", m.group(1))]
    if not found:
        return line, None, False
    last = found[-1]
    label = line[:last.start()].strip(" |:-\t")
    if not re.search(r"[A-Za-z]{2}", label) or re.fullmatch(r"(19|20)\d\d", last.group(1)):
        return line, None, False
    if re.match(r"\s*days\b", line[last.end():], re.I):  # "... above 90 days" with no amount after it
        return line, None, False
    return label, _amount(last.group(1)), last.group(2) == "%"


def _key(label: str) -> str | None:
    clean = re.sub(r"\s+", " ", label.replace("|", " ")).strip()
    return next((k for k, pattern in KEYS if pattern.search(clean)), None)


def rules(pages: list[dict], ctx: dict) -> list[dict]:
    whole = "\n".join(p.get("text") or "" for p in pages)
    as_of = _as_of(whole) or ctx.get("asOfDate")
    currency, scale = _money(whole, ctx)
    unit = f"{currency}_{scale}" if currency and scale else "UNSTATED"
    out, seen = [], set()
    for p in pages:
        for line in (p.get("text") or "").splitlines():
            label, value, percent = _split(line)
            key = _key(label) if value is not None else None
            if key in MARGINS and not percent and p.get("sheet") and 0 < value <= 1:
                value, percent = round(value * 100, 6), True  # an Excel percent cell holds 0.25 for 25 %
            if key is None or key in seen or (key in MARGINS) != percent:
                continue  # a margin is only a printed percentage; "less margin @ 25% | 300" is an amount row
            seen.add(key)
            issues = [] if key in MARGINS or unit != "UNSTATED" else [
                issue("UNITS_NOT_STATED", "the statement does not say the currency or the scale (lakh, crore ...)")]
            f = make_field(PACK, pages, GROUP, key,
                           {"amount": value, "unit": "PERCENT" if key in MARGINS else unit,
                            "currency": None if key in MARGINS else currency, "scale": None if key in MARGINS
                            else scale, "asOfDate": as_of},
                           p.get("no"), line.strip(), confidence=0.9 if not issues else 0.6, issues=issues,
                           cell_ref=f"{p['sheet']}!" if p.get("sheet") else None)  # the sheet; rows carry no cell
            if issues:
                f["status"] = "NEEDS_REVIEW"
            out.append(f)
    return out


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= TOLERANCE * max(abs(a), abs(b), 1.0)


def drawing_power(v: dict[str, float]) -> float | None:
    """(stock - creditors) x (1 - stock margin) + receivables up to 90 days x (1 - receivables margin)."""
    stock, rec = v.get("TOTAL_STOCK"), v.get("RECEIVABLES_UPTO_90_DAYS")
    ms, mr = v.get("MARGIN_STOCK_PCT"), v.get("MARGIN_RECEIVABLES_PCT")
    if None in (stock, rec, ms, mr):
        return None
    return (stock - v.get("TRADE_CREDITORS", 0.0)) * (1 - ms / 100) + rec * (1 - mr / 100)


def checks(fields: list[dict], ctx: dict) -> list[dict]:
    v = {f["name"]: float(f["value"]["amount"]) for f in fields
         if f["group"] == GROUP and f["value"].get("amount") is not None}
    warnings = []
    if not v:
        return [issue("NOTHING_FOUND", "no stock statement amounts found")]
    parts = [v[k] for k in ("RAW_MATERIALS", "WORK_IN_PROGRESS", "FINISHED_GOODS", "STOCK_IN_TRANSIT") if k in v]
    if "TOTAL_STOCK" in v and len(parts) >= 2 and not _close(sum(parts), v["TOTAL_STOCK"]):
        warnings.append(issue("TOTALS_DO_NOT_ADD", f"stock lines add to {sum(parts):,.2f}, total stock "
                                                   f"{v['TOTAL_STOCK']:,.2f}"))
    split = [v.get("RECEIVABLES_UPTO_90_DAYS"), v.get("RECEIVABLES_OVER_90_DAYS")]
    if "RECEIVABLES_TOTAL" in v and None not in split and not _close(sum(split), v["RECEIVABLES_TOTAL"]):
        warnings.append(issue("TOTALS_DO_NOT_ADD", f"receivables add to {sum(split):,.2f}, total receivables "
                                                   f"{v['RECEIVABLES_TOTAL']:,.2f}"))
    computed = drawing_power(v)
    if computed is None:
        warnings.append(issue("DP_NOT_RECOMPUTED", "the drawing power could not be recomputed: total stock, "
                                                   "receivables up to 90 days and both margins are needed"))
    elif "DRAWING_POWER" in v and not _close(computed, v["DRAWING_POWER"]):
        warnings.append(issue("DP_MISMATCH", f"drawing power printed {v['DRAWING_POWER']:,.2f}, recomputed "
                                             f"{computed:,.2f}"))
    dp, limit, used = v.get("DRAWING_POWER"), v.get("SANCTIONED_LIMIT"), v.get("OUTSTANDING")
    if "DP_SHORTFALL" in v and None not in (dp, limit, used):
        expected = max(0.0, used - min(dp, limit))
        if not _close(expected, v["DP_SHORTFALL"]):
            warnings.append(issue("SHORTFALL_MISMATCH", f"shortfall printed {v['DP_SHORTFALL']:,.2f}, outstanding "
                                                        f"minus the lower of drawing power and limit {expected:,.2f}"))
    if not any(f["value"].get("asOfDate") for f in fields):
        warnings.append(issue("PERIOD_DATE_MISSING", "the statement date was not found"))
    return warnings
