"""PDF 合併／分割核心邏輯。

這個模組完全不依賴介面（PySide6），可以單獨用命令列或 pytest 測試。
所有頁碼對使用者都是「從 1 開始」，程式內部則轉成從 0 開始的索引。
"""
from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Sequence

from pypdf import PdfReader, PdfWriter
from pypdf.errors import DependencyError, PdfReadError

ProgressFn = Callable[[int, int, str], None]
CancelFn = Callable[[], bool]


# ---------------------------------------------------------------------------
# 例外
# ---------------------------------------------------------------------------
class PdfToolError(Exception):
    """可以直接顯示給使用者看的錯誤。"""


class PasswordRequired(PdfToolError):
    def __init__(self, path: str | os.PathLike):
        super().__init__(f"「{Path(path).name}」已加密，需要密碼才能開啟")
        self.path = str(path)


class Cancelled(PdfToolError):
    def __init__(self) -> None:
        super().__init__("已取消")


def _no_progress(done: int, total: int, message: str) -> None:
    pass


def _never_cancel() -> bool:
    return False


# ---------------------------------------------------------------------------
# 頁碼解析
# ---------------------------------------------------------------------------
def _normalize(text: str) -> str:
    # NFKC：全形數字／逗號／～／－ 轉成半形
    text = unicodedata.normalize("NFKC", text)
    for ch in "、;":
        text = text.replace(ch, ",")
    for ch in "~–—":
        text = text.replace(ch, "-")
    return text


def parse_range_groups(text: str, total: int) -> list[list[int]]:
    """把「1-3, 5, 8-」解析成多組頁面索引（從 0 開始），每個逗號分隔的段落為一組。

    支援：
      5       單頁
      1-3     範圍
      8-      第 8 頁到最後
      -3      第 1 頁到第 3 頁
      5-1     反向（5,4,3,2,1）
    也接受全形字元與「、」「；」「～」。
    """
    text = _normalize(text or "")
    if not text.strip():
        raise PdfToolError("請輸入頁碼範圍")

    groups: list[list[int]] = []
    for raw in text.split(","):
        part = re.sub(r"\s+", "", raw)
        if not part:
            continue
        m = re.fullmatch(r"(\d*)-(\d*)", part)
        if m:
            if not m.group(1) and not m.group(2):
                raise PdfToolError(f"無法辨識的頁碼：「{raw.strip()}」")
            start = int(m.group(1)) if m.group(1) else 1
            end = int(m.group(2)) if m.group(2) else total
        elif part.isdigit():
            start = end = int(part)
        else:
            raise PdfToolError(f"無法辨識的頁碼：「{raw.strip()}」")

        for n in (start, end):
            if n < 1 or n > total:
                raise PdfToolError(f"頁碼「{part}」超出範圍（本檔共 {total} 頁）")

        step = 1 if end >= start else -1
        groups.append(list(range(start - 1, end - 1 + step, step)))

    if not groups:
        raise PdfToolError("請輸入頁碼範圍")
    return groups


def parse_page_ranges(text: str, total: int) -> list[int]:
    """把「1-3, 5, 8-」解析成一串頁面索引（從 0 開始），保留輸入順序。"""
    return [p for group in parse_range_groups(text, total) for p in group]


# ---------------------------------------------------------------------------
# 讀檔
# ---------------------------------------------------------------------------
def open_reader(path: str | os.PathLike, password: Optional[str] = None) -> PdfReader:
    path = Path(path)
    if not path.is_file():
        raise PdfToolError(f"找不到檔案：{path}")
    try:
        reader = PdfReader(str(path))
    except (PdfReadError, OSError, ValueError) as e:
        raise PdfToolError(f"「{path.name}」無法讀取，可能不是 PDF 或檔案已損壞。\n（{e}）") from e

    if reader.is_encrypted:
        try:
            ok = reader.decrypt(password or "")
        except DependencyError as e:
            raise PdfToolError("這個 PDF 使用 AES 加密，需要安裝 cryptography 套件") from e
        if not ok:
            raise PasswordRequired(path)
    return reader


def _count_pages(reader: PdfReader, path: str | os.PathLike) -> int:
    try:
        return len(reader.pages)
    except Exception as e:  # 損壞的頁面樹
        raise PdfToolError(f"「{Path(path).name}」頁面結構損壞，無法讀取頁數。\n（{e}）") from e


def page_count(path: str | os.PathLike, password: Optional[str] = None) -> int:
    return _count_pages(open_reader(path, password), path)


# ---------------------------------------------------------------------------
# 寫檔（先寫暫存檔再取代，避免寫到一半留下壞檔）
# ---------------------------------------------------------------------------
def _write(writer: PdfWriter, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_name(output.name + ".tmp")
    try:
        with open(tmp, "wb") as f:
            writer.write(f)
        os.replace(tmp, output)
    except PermissionError as e:
        tmp.unlink(missing_ok=True)
        raise PdfToolError(
            f"無法寫入「{output.name}」，檔案可能正被其他程式（例如 PDF 閱讀器）開啟，或沒有寫入權限。"
        ) from e
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


# ---------------------------------------------------------------------------
# 合併
# ---------------------------------------------------------------------------
@dataclass
class MergeItem:
    path: str
    pages: str = ""                 # 空字串 = 全部頁面
    password: Optional[str] = None


def merge_pdfs(
    items: Sequence[MergeItem],
    output: str | os.PathLike,
    *,
    bookmark_per_file: bool = True,
    keep_outlines: bool = True,
    progress: ProgressFn = _no_progress,
    is_cancelled: CancelFn = _never_cancel,
) -> int:
    """依序合併多個 PDF，回傳輸出檔的總頁數。"""
    if not items:
        raise PdfToolError("請先加入要合併的 PDF")

    output = Path(output)
    out_resolved = output.resolve()
    for it in items:
        if Path(it.path).resolve() == out_resolved:
            raise PdfToolError("輸出檔不能和來源檔相同，請換一個檔名")

    writer = PdfWriter()
    total_pages = 0
    n = len(items)
    for i, it in enumerate(items):
        if is_cancelled():
            raise Cancelled()
        name = Path(it.path).name
        progress(i, n, f"合併中：{name}")

        reader = open_reader(it.path, it.password)
        count = _count_pages(reader, it.path)
        try:
            pages = parse_page_ranges(it.pages, count) if it.pages.strip() else list(range(count))
        except PdfToolError as e:
            raise PdfToolError(f"「{name}」：{e}") from e

        writer.append(
            reader,
            outline_item=Path(it.path).stem if bookmark_per_file else None,
            pages=pages,
            import_outline=keep_outlines,
        )
        total_pages += len(pages)

    if is_cancelled():
        raise Cancelled()
    progress(n, n, "寫入檔案…")
    _write(writer, output)
    return total_pages


# ---------------------------------------------------------------------------
# 分割
# ---------------------------------------------------------------------------
SPLIT_EACH = "each"        # 每頁一個檔案
SPLIT_EVERY_N = "every_n"  # 每 N 頁一個檔案
SPLIT_RANGES = "ranges"    # 依範圍，每段一個檔案
SPLIT_EXTRACT = "extract"  # 擷取指定頁面，合成一個檔案


def _build_groups(mode: str, total: int, every_n: int, ranges: str) -> list[list[int]]:
    if mode == SPLIT_EACH:
        return [[i] for i in range(total)]
    if mode == SPLIT_EVERY_N:
        if every_n < 1:
            raise PdfToolError("每份頁數至少要 1 頁")
        return [list(range(s, min(s + every_n, total))) for s in range(0, total, every_n)]
    if mode == SPLIT_RANGES:
        return parse_range_groups(ranges, total)
    if mode == SPLIT_EXTRACT:
        return [parse_page_ranges(ranges, total)]
    raise ValueError(f"未知的分割模式：{mode}")


def _output_name(mode: str, stem: str, index: int, count: int, group: list[int], total: int) -> str:
    if mode == SPLIT_EXTRACT:
        return f"{stem}_擷取.pdf"
    if mode == SPLIT_EACH:
        width = max(3, len(str(total)))
        return f"{stem}_p{group[0] + 1:0{width}d}.pdf"
    width = max(3, len(str(count)))
    first, last = group[0] + 1, group[-1] + 1
    label = f"p{first}" if first == last else f"p{first}-{last}"
    return f"{stem}_{index:0{width}d}_{label}.pdf"


def split_pdf(
    src: str | os.PathLike,
    out_dir: str | os.PathLike,
    mode: str,
    *,
    every_n: int = 1,
    ranges: str = "",
    password: Optional[str] = None,
    progress: ProgressFn = _no_progress,
    is_cancelled: CancelFn = _never_cancel,
) -> list[Path]:
    """分割 PDF，回傳產生的檔案路徑清單。"""
    reader = open_reader(src, password)
    total = _count_pages(reader, src)
    groups = _build_groups(mode, total, every_n, ranges)

    stem = Path(src).stem
    out_dir = Path(out_dir)
    outputs: list[Path] = []
    n = len(groups)
    for i, group in enumerate(groups, 1):
        if is_cancelled():
            raise Cancelled()
        name = _output_name(mode, stem, i, n, group, total)
        progress(i - 1, n, f"輸出：{name}")

        writer = PdfWriter()
        for p in group:
            writer.add_page(reader.pages[p])
        path = out_dir / name
        _write(writer, path)
        outputs.append(path)

    progress(n, n, "完成")
    return outputs
