"""介面冒煙測試（offscreen，不會真的跳出視窗）。"""
import pytest
from pypdf import PdfReader

pytest.importorskip("PySide6")

from PySide6.QtCore import QCoreApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import ui.common  # noqa: E402
from main import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(app, monkeypatch):
    monkeypatch.setattr(ui.common, "show_done", lambda *a, **k: None)
    monkeypatch.setattr("ui.merge_tab.show_done", lambda *a, **k: None)
    monkeypatch.setattr("ui.split_tab.show_done", lambda *a, **k: None)
    w = MainWindow()
    yield w
    w.close()


def wait(tab):
    while tab.is_busy():
        QCoreApplication.processEvents()


def test_open_files_routes_to_tabs(win, pdf_factory):
    a = pdf_factory("a.pdf", 2)
    b = pdf_factory("b.pdf", 3)
    win.open_files([str(a), str(b)])
    assert win.tabs.currentWidget() is win.merge_tab
    assert win.merge_tab.list.count() == 2
    assert "2 個檔案，共 5 頁" in win.merge_tab.summary.text()

    win.open_files([str(a)])
    assert win.tabs.currentWidget() is win.split_tab
    assert "共 2 頁" in win.split_tab.info.text()


def test_merge_via_gui(win, pdf_factory, tmp_path, monkeypatch):
    a = pdf_factory("a.pdf", 2)
    b = pdf_factory("b.pdf", 3)
    out = tmp_path / "merged.pdf"
    win.merge_tab.add_files([str(a), str(b)])
    win.merge_tab.list.setCurrentRow(1)
    win.merge_tab.move_selected(-1)  # b 移到最前
    monkeypatch.setattr("ui.merge_tab.QFileDialog.getSaveFileName", lambda *a, **k: (str(out), ""))
    win.merge_tab.merge()
    wait(win.merge_tab)
    assert [int(p.mediabox.width) for p in PdfReader(str(out)).pages] == [100, 101, 102, 100, 101]


def test_split_via_gui(win, pdf_factory, tmp_path):
    src = pdf_factory("doc.pdf", 5)
    tab = win.split_tab
    tab.set_source(str(src))
    tab.rb_ranges.setChecked(True)
    tab.ranges_edit.setText("1-2, 9")
    assert "超出範圍" in tab.preview.text()
    assert not tab.start_btn.isEnabled()
    tab.ranges_edit.setText("1-2, 3-")
    assert tab.preview.text() == "將產生 2 個檔案"
    tab.out_edit.setText(str(tmp_path / "out"))
    tab.start()
    wait(tab)
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["doc_001_p1-2.pdf", "doc_002_p3-5.pdf"]
