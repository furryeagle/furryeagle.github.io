"""「合併」分頁。"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from pdf_core import MergeItem, PdfToolError, merge_pdfs, parse_page_ranges
from ui.common import TaskTab, collect_pdfs, open_with_password, show_done

ROLE = Qt.ItemDataRole.UserRole


class FileList(QListWidget):
    """可從檔案總管拖入檔案，也可在清單內拖曳調整順序。"""

    filesDropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setAcceptDrops(True)
        self.setAlternatingRowColors(True)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dropEvent(self, e):
        if e.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
            e.acceptProposedAction()
            self.filesDropped.emit(paths)
        else:
            super().dropEvent(e)


class MergeTab(TaskTab):
    def __init__(self, parent=None):
        super().__init__(parent)

        hint = QLabel("把 PDF 或資料夾拖進清單，拖曳可調整順序；雙擊項目可指定要合併的頁碼。")
        hint.setWordWrap(True)

        self.list = FileList()
        self.list.filesDropped.connect(self.add_files)
        self.list.itemDoubleClicked.connect(lambda _: self.edit_pages())
        self.list.model().rowsInserted.connect(self._update_summary)
        self.list.model().rowsRemoved.connect(self._update_summary)

        def btn(text, slot):
            b = QPushButton(text)
            b.clicked.connect(slot)
            return b

        side = QVBoxLayout()
        side.addWidget(btn("加入檔案…", self.browse))
        side.addWidget(btn("移除", self.remove_selected))
        side.addWidget(btn("上移", lambda: self.move_selected(-1)))
        side.addWidget(btn("下移", lambda: self.move_selected(1)))
        side.addWidget(btn("設定頁碼…", self.edit_pages))
        side.addWidget(btn("依檔名排序", self.sort_by_name))
        side.addWidget(btn("清空", self.list.clear))
        side.addStretch(1)

        middle = QHBoxLayout()
        middle.addWidget(self.list, 1)
        middle.addLayout(side)

        self.bookmark_cb = QCheckBox("以檔名建立書籤")
        self.bookmark_cb.setChecked(True)
        self.keep_outline_cb = QCheckBox("保留原檔書籤")
        self.keep_outline_cb.setChecked(True)
        self.summary = QLabel()
        self.merge_btn = QPushButton("合併並儲存…")
        self.merge_btn.setMinimumHeight(36)
        self.merge_btn.clicked.connect(self.merge)

        options = QHBoxLayout()
        options.addWidget(self.bookmark_cb)
        options.addWidget(self.keep_outline_cb)
        options.addStretch(1)
        options.addWidget(self.summary)
        options.addWidget(self.merge_btn)

        layout = QVBoxLayout(self.controls)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(hint)
        layout.addLayout(middle, 1)
        layout.addLayout(options)

        self._update_summary()

    # --- 清單操作 -------------------------------------------------------------
    def add_files(self, paths: list[str]) -> None:
        if self.is_busy():
            return
        for path in collect_pdfs(paths):
            info = open_with_password(self, path)
            if info is None:
                continue
            count, password = info
            item = QListWidgetItem()
            item.setData(ROLE, {"path": path, "count": count, "pages": "", "password": password})
            item.setToolTip(path)
            self._refresh_item(item)
            self.list.addItem(item)

    def browse(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "選擇要合併的 PDF", "", "PDF 檔案 (*.pdf)")
        if files:
            self.add_files(files)

    def remove_selected(self) -> None:
        for item in self.list.selectedItems():
            self.list.takeItem(self.list.row(item))

    def move_selected(self, delta: int) -> None:
        rows = sorted(self.list.row(i) for i in self.list.selectedItems())
        if not rows:
            return
        if delta < 0 and rows[0] == 0 or delta > 0 and rows[-1] == self.list.count() - 1:
            return
        order = rows if delta < 0 else reversed(rows)
        for row in order:
            item = self.list.takeItem(row)
            self.list.insertItem(row + delta, item)
            item.setSelected(True)

    def sort_by_name(self) -> None:
        self.list.sortItems()

    def edit_pages(self) -> None:
        item = self.list.currentItem()
        if item is None:
            return
        data = item.data(ROLE)
        text = data["pages"]
        while True:
            text, ok = QInputDialog.getText(
                self,
                "設定頁碼",
                f"{Path(data['path']).name}（共 {data['count']} 頁）\n"
                "例：1-3, 5, 8-　空白代表全部頁面；5-1 代表反向",
                text=text,
            )
            if not ok:
                return
            if not text.strip():
                break
            try:
                parse_page_ranges(text, data["count"])
                break
            except PdfToolError as e:
                QMessageBox.warning(self, "頁碼格式錯誤", str(e))
        data["pages"] = text.strip()
        item.setData(ROLE, data)
        self._refresh_item(item)
        self._update_summary()

    def _refresh_item(self, item: QListWidgetItem) -> None:
        d = item.data(ROLE)
        text = f"{Path(d['path']).name}　（{d['count']} 頁）"
        if d["pages"]:
            text += f"　▸ 頁碼：{d['pages']}"
        if d["password"] is not None:
            text += "　🔒"
        item.setText(text)

    def _items(self) -> list[dict]:
        return [self.list.item(i).data(ROLE) for i in range(self.list.count())]

    def _update_summary(self, *_) -> None:
        total = 0
        for d in self._items():
            try:
                total += len(parse_page_ranges(d["pages"], d["count"])) if d["pages"] else d["count"]
            except PdfToolError:
                pass
        self.summary.setText(f"{self.list.count()} 個檔案，共 {total} 頁")
        self.merge_btn.setEnabled(self.list.count() > 0)

    # --- 合併 -----------------------------------------------------------------
    def merge(self) -> None:
        data = self._items()
        if not data:
            return
        default = str(Path(data[0]["path"]).with_name("合併.pdf"))
        out, _ = QFileDialog.getSaveFileName(self, "儲存合併後的 PDF", default, "PDF 檔案 (*.pdf)")
        if not out:
            return
        if not out.lower().endswith(".pdf"):
            out += ".pdf"

        items = [MergeItem(d["path"], d["pages"], d["password"]) for d in data]
        out_path = Path(out)

        def done(total_pages: int) -> None:
            show_done(self, f"已合併 {len(items)} 個檔案，共 {total_pages} 頁。\n{out_path}",
                      file=out_path, folder=out_path.parent)

        self.run_task(
            done,
            merge_pdfs,
            items,
            out_path,
            bookmark_per_file=self.bookmark_cb.isChecked(),
            keep_outlines=self.keep_outline_cb.isChecked(),
        )
