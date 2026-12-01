import os
import sys
from pathlib import Path

import pytest
from pypdf import PdfWriter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def make_pdf(path: Path, pages: int, base_width: int = 100, password: str | None = None) -> Path:
    """建立測試用 PDF：第 i 頁寬度 = base_width + i，方便辨認是哪一頁。"""
    w = PdfWriter()
    for i in range(pages):
        w.add_blank_page(width=base_width + i, height=200)
    if password:
        w.encrypt(password)
    with open(path, "wb") as f:
        w.write(f)
    return path


@pytest.fixture
def pdf_factory(tmp_path):
    def factory(name: str, pages: int, base_width: int = 100, password: str | None = None) -> Path:
        return make_pdf(tmp_path / name, pages, base_width, password)
    return factory
