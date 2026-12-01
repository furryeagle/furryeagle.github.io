import pytest
from pypdf import PdfReader

from pdf_core import (
    SPLIT_EACH,
    SPLIT_EVERY_N,
    SPLIT_EXTRACT,
    SPLIT_RANGES,
    Cancelled,
    MergeItem,
    PasswordRequired,
    PdfToolError,
    merge_pdfs,
    page_count,
    parse_page_ranges,
    parse_range_groups,
    split_pdf,
)


def widths(path):
    return [int(p.mediabox.width) for p in PdfReader(str(path)).pages]


# --- 頁碼解析 ------------------------------------------------------------------
@pytest.mark.parametrize("text, expected", [
    ("1-3,5", [0, 1, 2, 4]),
    (" 1 - 3 , 5 ", [0, 1, 2, 4]),
    ("8-", [7, 8, 9]),
    ("-2", [0, 1]),
    ("3-1", [2, 1, 0]),
    ("１－３，５", [0, 1, 2, 4]),        # 全形
    ("1~2、4", [0, 1, 3]),
    ("2,2", [1, 1]),
])
def test_parse_page_ranges(text, expected):
    assert parse_page_ranges(text, 10) == expected


@pytest.mark.parametrize("text", ["", "  ", "0", "11", "1-11", "abc", "-", "1-2-3", ","])
def test_parse_page_ranges_invalid(text):
    with pytest.raises(PdfToolError):
        parse_page_ranges(text, 10)


def test_parse_range_groups():
    assert parse_range_groups("1-2, 3, 4-", 5) == [[0, 1], [2], [3, 4]]


# --- 合併 ----------------------------------------------------------------------
def test_merge_all_pages_with_bookmarks(pdf_factory, tmp_path):
    a = pdf_factory("a.pdf", 2, 100)
    b = pdf_factory("b.pdf", 3, 200)
    out = tmp_path / "out.pdf"
    total = merge_pdfs([MergeItem(str(a)), MergeItem(str(b))], out)
    assert total == 5
    assert widths(out) == [100, 101, 200, 201, 202]
    titles = [o.title for o in PdfReader(str(out)).outline]
    assert titles == ["a", "b"]


def test_merge_selected_pages_no_bookmarks(pdf_factory, tmp_path):
    a = pdf_factory("a.pdf", 5, 100)
    b = pdf_factory("b.pdf", 3, 200)
    out = tmp_path / "out.pdf"
    merge_pdfs([MergeItem(str(a), "5-4"), MergeItem(str(b), "2")], out, bookmark_per_file=False)
    assert widths(out) == [104, 103, 201]
    assert PdfReader(str(out)).outline == []


def test_merge_encrypted(pdf_factory, tmp_path):
    a = pdf_factory("a.pdf", 2, 100, password="secret")
    out = tmp_path / "out.pdf"
    with pytest.raises(PasswordRequired):
        merge_pdfs([MergeItem(str(a))], out)
    with pytest.raises(PasswordRequired):
        merge_pdfs([MergeItem(str(a), password="wrong")], out)
    merge_pdfs([MergeItem(str(a), password="secret")], out)
    reader = PdfReader(str(out))
    assert not reader.is_encrypted
    assert len(reader.pages) == 2


def test_merge_rejects_output_same_as_input(pdf_factory):
    a = pdf_factory("a.pdf", 2)
    with pytest.raises(PdfToolError, match="相同"):
        merge_pdfs([MergeItem(str(a))], a)


def test_merge_bad_range_names_file(pdf_factory, tmp_path):
    a = pdf_factory("a.pdf", 2)
    with pytest.raises(PdfToolError, match="a.pdf"):
        merge_pdfs([MergeItem(str(a), "5")], tmp_path / "out.pdf")


def test_merge_empty():
    with pytest.raises(PdfToolError):
        merge_pdfs([], "x.pdf")


def test_merge_cancel_leaves_no_file(pdf_factory, tmp_path):
    a = pdf_factory("a.pdf", 2)
    out = tmp_path / "out.pdf"
    with pytest.raises(Cancelled):
        merge_pdfs([MergeItem(str(a))], out, is_cancelled=lambda: True)
    assert not out.exists()


def test_merge_progress(pdf_factory, tmp_path):
    a = pdf_factory("a.pdf", 1)
    b = pdf_factory("b.pdf", 1)
    calls = []
    merge_pdfs([MergeItem(str(a)), MergeItem(str(b))], tmp_path / "o.pdf",
               progress=lambda d, t, m: calls.append((d, t)))
    assert calls == [(0, 2), (1, 2), (2, 2)]


# --- 讀檔錯誤 --------------------------------------------------------------------
def test_not_a_pdf(tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"this is not a pdf")
    with pytest.raises(PdfToolError, match="bad.pdf"):
        page_count(bad)


def test_missing_file(tmp_path):
    with pytest.raises(PdfToolError, match="找不到"):
        page_count(tmp_path / "nope.pdf")


# --- 分割 ----------------------------------------------------------------------
def test_split_each(pdf_factory, tmp_path):
    src = pdf_factory("doc.pdf", 3)
    outs = split_pdf(src, tmp_path / "out", SPLIT_EACH)
    assert [o.name for o in outs] == ["doc_p001.pdf", "doc_p002.pdf", "doc_p003.pdf"]
    assert [widths(o) for o in outs] == [[100], [101], [102]]


def test_split_every_n(pdf_factory, tmp_path):
    src = pdf_factory("doc.pdf", 5)
    outs = split_pdf(src, tmp_path / "out", SPLIT_EVERY_N, every_n=2)
    assert [o.name for o in outs] == ["doc_001_p1-2.pdf", "doc_002_p3-4.pdf", "doc_003_p5.pdf"]
    assert [widths(o) for o in outs] == [[100, 101], [102, 103], [104]]


def test_split_ranges(pdf_factory, tmp_path):
    src = pdf_factory("doc.pdf", 6)
    outs = split_pdf(src, tmp_path / "out", SPLIT_RANGES, ranges="1-2, 4-")
    assert [widths(o) for o in outs] == [[100, 101], [103, 104, 105]]


def test_extract(pdf_factory, tmp_path):
    src = pdf_factory("doc.pdf", 6)
    outs = split_pdf(src, tmp_path / "out", SPLIT_EXTRACT, ranges="6, 1-2")
    assert [o.name for o in outs] == ["doc_擷取.pdf"]
    assert widths(outs[0]) == [105, 100, 101]


def test_split_encrypted(pdf_factory, tmp_path):
    src = pdf_factory("doc.pdf", 2, password="pw")
    with pytest.raises(PasswordRequired):
        split_pdf(src, tmp_path / "out", SPLIT_EACH)
    outs = split_pdf(src, tmp_path / "out", SPLIT_EACH, password="pw")
    assert len(outs) == 2


def test_split_every_n_invalid(pdf_factory, tmp_path):
    src = pdf_factory("doc.pdf", 2)
    with pytest.raises(PdfToolError):
        split_pdf(src, tmp_path / "out", SPLIT_EVERY_N, every_n=0)
