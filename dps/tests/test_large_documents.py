"""Large documents (Phase 1, 22 Nov 2026). The parse time limit was always the 120 s minimum, because the page count
was never passed (a 100-page agreement timed out on a busy machine); a PDF too long for the LIGHT pool tried it first
and only then moved to HEAVY; and the HEAVY limit of 900 s was too short for a 396-page facility agreement."""

from __future__ import annotations

import io
import re
import zlib

import pytest
from test_phase2_ingest import text_pdf
from test_phase2_worker import AGREEMENT, make_worker, submit

from dps import jobs
from dps.ingest.pipeline import LIGHT_MAX_PAGES, page_hint
from dps.models import Job
from dps.parse import sandbox
from dps.parse.sandbox import RANGE_PAGES, in_ranges


def test_the_page_count_is_read_without_parsing():
    assert page_hint(text_pdf([AGREEMENT] * 7), "PDF") == 7
    assert page_hint(b"not a pdf", "PDF") is None
    assert page_hint(b"a,b\n1,2\n", "CSV") is None


def test_the_parse_gets_the_page_count_so_its_time_limit_scales(client, app, settings, tmp_path):
    w, _, _, _ = make_worker(app, settings, tmp_path, [])
    hints: list = []
    w.ingestor._parse = lambda req, hint: (hints.append(hint), sandbox.parse_in_process(req))[1]
    submit(client, app, text_pdf([AGREEMENT] * 3), "dv-hint", "key-hint-00001")
    w.run_once()
    assert hints == [3]
    assert sandbox.Limits().wall_clock(100) == 600.0  # a 100-page agreement: 10 minutes, not 2


def test_a_pdf_too_long_for_the_light_pool_goes_to_heavy_without_trying(client, app, settings, tmp_path):
    w, _, _, _ = make_worker(app, settings, tmp_path, [])
    parsed: list = []
    w.ingestor._parse = lambda req, hint: (parsed.append(hint), sandbox.parse_in_process(req))[1]
    job_id = submit(client, app, text_pdf(["Page"] * (LIGHT_MAX_PAGES + 1)), "dv-long", "key-long-00001")
    w.run_once()
    with app.state.db.session_factory() as s:
        job = s.get(Job, job_id)
        assert (job.status, job.pool) == (jobs.QUEUED, "HEAVY")
    assert parsed == []


def test_the_heavy_pool_has_time_for_a_long_agreement():
    assert sandbox.Limits.for_pool("HEAVY").wall_clock(396) == 3600.0
    assert sandbox.Limits.for_pool("LIGHT").wall_clock(LIGHT_MAX_PAGES) <= sandbox.Limits().max_seconds

def test_the_page_count_is_read_from_compressed_object_streams(tmp_path):
    # Big-file run, 29 Nov 2026: a 140-page statement kept its page objects in compressed object streams, so the
    # count was unknown, the LIGHT pool tried it with a 40-page limit and lost 4.5 minutes before moving it to HEAVY.
    import pikepdf

    out = tmp_path / "packed.pdf"
    with pikepdf.open(io.BytesIO(text_pdf([AGREEMENT] * 9))) as pdf:
        pdf.save(out, object_stream_mode=pikepdf.ObjectStreamMode.generate)
    data = out.read_bytes()
    assert b"/ObjStm" in data and not re.search(rb"/Type\s*/Page(?![s\w])", data)
    assert page_hint(data, "PDF") == 9


def test_a_compressed_bomb_does_not_blow_up_the_page_count():
    bomb = zlib.compress(b"0" * (200 << 20))  # 200 MB of zeros in about 200 KB
    data = b"%PDF-1.7\n1 0 obj\n<</Type/ObjStm/N 1/First 4/Filter/FlateDecode/Length " + str(len(bomb)).encode()
    data += b">>stream\n"
    assert page_hint(data + bomb + b"\nendstream\nendobj\n", "PDF") is None


def _whole_and_ranges(data: bytes, hint: int, parallel: int = 3):
    seen: list = []

    def parse(req, pages_hint):
        seen.append(req.pages)
        return sandbox.parse_in_process(req)

    req = sandbox.ParseRequest(data, "PDF", "sha", "dv-r", ocr=False)
    return sandbox.parse_in_process(req), in_ranges(parse, parallel)(req, hint), seen


def test_a_long_pdf_read_in_ranges_gives_the_same_page_model():
    # Big-file run, 29 Nov 2026: a 281-page agreement read on one CPU core for 15 minutes; ranges read at once
    # must give exactly the page model of one child reading the whole file (pages, text, boxes, tables, segments)
    data = text_pdf([f"{AGREEMENT}\nPage marker {n}" for n in range(1, 91)])
    whole, joined, seen = _whole_and_ranges(data, 90)
    assert sorted(seen) == [(1, 40), (41, 80), (81, 1_000_000)]
    assert joined == whole
    assert [p["no"] for p in joined["pages"]] == list(range(1, 91)) and joined["pageCount"] == 90


def test_pages_past_an_under_counted_hint_are_still_read():
    data = text_pdf([AGREEMENT] * 50)
    whole, joined, _ = _whole_and_ranges(data, 45)  # the count found fewer pages than the file has
    assert joined == whole and joined["pageCount"] == 50


def test_short_pdfs_statements_and_one_child_are_read_whole():
    calls: list = []
    parse = in_ranges(lambda req, hint: calls.append(req.pages) or {}, 4)
    pdf = sandbox.ParseRequest(b"%PDF", "PDF", "sha")
    parse(pdf, RANGE_PAGES)
    parse(sandbox.ParseRequest(b"%PDF", "PDF", "sha", statement=(".pdf", "E", "S")), 300)
    parse(sandbox.ParseRequest(b"x", "XLSX", "sha"), 300)
    in_ranges(lambda req, hint: calls.append(req.pages) or {}, 1)(pdf, 300)
    assert calls == [None, None, None, None]


def test_a_failed_range_fails_the_parse():
    def parse(req, hint):
        if req.pages and req.pages[0] == 41:
            raise sandbox.ParseTimeout("Parsing took longer than 600 s.")
        return {}

    with pytest.raises(sandbox.ParseTimeout):
        in_ranges(parse, 2)(sandbox.ParseRequest(b"%PDF", "PDF", "sha"), 100)


def test_the_heavy_engine_reads_docling_pages_inside_its_range():
    from dps.parse.engine import HeavyEngine, Page, ParserEngine

    class Fast(ParserEngine):
        def parse(self, pdf_bytes, pages_range=None):
            return [Page(n, "" if n == 43 else "x" * 50, "NONE" if n == 43 else "TEXT", 0.0 if n == 43 else 0.9)
                     for n in range(pages_range[0], pages_range[1] + 1)]

    pages = HeavyEngine(Fast(), lambda data, first, last: {n: f"docling {n}" for n in range(first, last + 1)}) \
        .parse(b"%PDF", (41, 45))
    assert [(p.no, p.method) for p in pages] == [(41, "TEXT"), (42, "TEXT"), (43, "DOCLING"), (44, "TEXT"),
                                                 (45, "TEXT")]


def test_the_parser_container_reads_a_long_pdf_in_ranges_over_its_children():
    from dps.parse.server import handle

    class Pool:
        size, seen = 3, []

        def parse(self, req, hint=None, target="parse"):
            self.seen.append(req.pages)
            return sandbox.parse_in_process(req)

    data = text_pdf([f"{AGREEMENT}\nPage marker {n}" for n in range(1, 91)])
    header = {"format": "PDF", "sha256": "sha", "versionId": "dv-r", "ocr": False, "pagesHint": 90}
    reply = handle(header, data, "STANDARD", Pool())
    assert sorted(Pool.seen) == [(1, 40), (41, 80), (81, 1_000_000)]
    whole = sandbox.parse_in_process(sandbox.ParseRequest(data, "PDF", "sha", "dv-r", ocr=False))
    assert reply == {"ok": True, "model": whole}
    Pool.seen.clear()
    Pool.size = 1  # one child (the default): the file is read whole
    handle(header, data, "STANDARD", Pool())
    assert Pool.seen == [None]


def test_a_worker_with_the_parser_container_does_not_split_itself(monkeypatch):
    from dps.ingest import pipeline
    from dps.parse import server

    sent: list = []
    monkeypatch.setattr(server.SocketParser, "parse", lambda self, req, hint=None, target="parse":
                        sent.append(req.pages) or {})
    pipeline.sandbox_parser("STANDARD", "/run/x.sock", 4)(sandbox.ParseRequest(b"%PDF", "PDF", "sha"), 300)
    assert sent == [None]


def test_the_parser_pool_hands_out_a_free_child():
    pool = sandbox.WarmPool(sandbox.Limits(), 2)
    used: list = []
    for parser in pool._all:
        parser.parse = lambda req, hint=None, target="parse", timeout=None, p=parser: used.append(p) or {}
    pool.parse(sandbox.ParseRequest(b"%PDF", "PDF", "sha"))
    first = pool._free.get()
    pool.parse(sandbox.ParseRequest(b"%PDF", "PDF", "sha"))  # the other one is free
    assert used[-1] is not first
    pool._free.put(first)


def test_a_long_amendment_sends_the_pages_with_most_keywords_not_the_first_ones():
    # Big-file run, 29 Nov 2026: a 375-page amendment and restatement had 156 keyword pages for 80 places; the first
    # 80 in page order were sent (pages 1-181), so the financial covenant on page 311 was never read
    from dps.skills.common import select_pages
    from dps.skills.runner import KEYWORDS

    pages = [{"no": n, "text": "This clause is amended." if n != 311 else
              "Section 7.11 Financial Covenant. This clause is amended: the covenant is deleted and substituted."}
             for n in range(1, 376)]
    candidate = {"source": {"page": 2}}
    chosen = [p["no"] for p in select_pages(pages, [candidate], KEYWORDS["amendment_diff"], 80)]
    # the rule candidate (page 2) first, then page 311 (most keywords), then equal pages in page order; the prompt
    # still gets them in page order
    assert chosen == [*range(1, 80), 311]
