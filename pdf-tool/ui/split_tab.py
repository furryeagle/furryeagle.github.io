"""「分割」分頁。"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QVBoxLayout,
)

from pdf_core import (
    SPLIT_EACH,
    SPLIT_EVERY_N,
    SPLIT_EXTRACT,
    SPLIT_RANGES,
    PdfToolError,
    parse_range_groups,
    split_pdf,
)
from ui.common import TaskTab, collect_pdfs, open_with_password, show_done


class SplitTab(TaskTab):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)

        self._src: Optional[str] = None
        self._count = 0
        self._password: Optional[str] = None

        # 來源檔
        self.src_edit = QLineEdit()
        self.src_edit.setReadOnly(True)
        self.src_edit.setPlaceholderText("選擇或拖入一個 PDF")
        src_btn = QPushButton("瀏覽…")
        src_btn.clicked.connect(self.browse_source)
        self.info = QLabel()

        src_row = QHBoxLayout()
        src_row.addWidget(QLabel("來源檔："))
        src_row.addWidget(self.src_edit, 1)
        src_row.addWidget(src_btn)

        # 模式
        self.rb_each = QRadioButton("每頁存成一個檔案")
        self.rb_every = QRadioButton("每")
        self.rb_ranges = QRadioButton("依範圍分割（每段一個檔案）")
        self.rb_extract = QRadioButton("擷取頁面（合成一個檔案）")
        self.rb_each.setChecked(True)
        self.mode_group = QButtonGroup(self)
        for rb in (self.rb_each, self.rb_every, self.rb_ranges, self.rb_extract):
            self.mode_group.addButton(rb)
            rb.toggled.connect(self._update_mode)

        self.every_spin = QSpinBox()
        self.every_spin.setRange(1, 100000)
        self.every_spin.setValue(10)
        self.ranges_edit = QLineEdit()
        self.ranges_edit.setPlaceholderText("例：1-5, 6-10, 11-")
        self.extract_edit = QLineEdit()
        self.extract_edit.setPlaceholderText("例：1-3, 5, 8-")
        self.preview = QLabel()
        self.preview.setWordWrap(True)
        for w in (self.ranges_edit, self.extract_edit):
            w.textChanged.connect(self._update_preview)
        self.every_spin.valueChanged.connect(self._update_preview)

        every_row = QHBoxLayout()
        every_row.addWidget(self.rb_every)
        every_row.addWidget(self.every_spin)
        every_row.addWidget(QLabel("頁存成一個檔案"))
        every_row.addStretch(1)

        mode_box = QGroupBox("分割方式")
        grid = QGridLayout(mode_box)
        grid.addWidget(self.rb_each, 0, 0, 1, 2)
        grid.addLayout(every_row, 1, 0, 1, 2)
        grid.addWidget(self.rb_ranges, 2, 0)
        grid.addWidget(self.ranges_edit, 2, 1)
        grid.addWidget(self.rb_extract, 3, 0)
        grid.addWidget(self.extract_edit, 3, 1)
        grid.addWidget(self.preview, 4, 0, 1, 2)
        grid.setColumnStretch(1, 1)

        # 輸出
        self.out_edit = QLineEdit()
        self.out_edit.setPlaceholderText("預設為來源檔所在資料夾下的「檔名_分割」")
        out_btn = QPushButton("瀏覽…")
        out_btn.clicked.connect(self.browse_out_dir)
        out_row = QHBoxLayout()
        out_row.addWidget(QLabel("輸出資料夾："))
        out_row.addWidget(self.out_edit, 1)
        out_row.addWidget(out_btn)

        self.start_btn = QPushButton("開始分割")
        self.start_btn.setMinimumHeight(36)
        self.start_btn.clicked.connect(self.start)
        run_row = QHBoxLayout()
        run_row.addStretch(1)
        run_row.addWidget(self.start_btn)

        layout = QVBoxLayout(self.controls)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(src_row)
        layout.addWidget(self.info)
        layout.addWidget(mode_box)
        layout.addLayout(out_row)
        layout.addStretch(1)
        layout.addLayout(run_row)

        self._update_mode()

    # --- 拖放 -----------------------------------------------------------------
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and not self.is_busy():
            e.acceptProposedAction()

    def dropEvent(self, e):
        files = collect_pdfs(u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile())
        if files:
            self.set_source(files[0])

    # --- 來源 / 輸出 ------------------------------------------------------------
    def browse_source(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "選擇要分割的 PDF", "", "PDF 檔案 (*.pdf)")
        if f:
            self.set_source(f)

    def set_source(self, path: str) -> None:
        info = open_with_password(self, path)
        if info is None:
            return
        self._src = path
        self._count, self._password = info
        self.src_edit.setText(path)
        lock = "（已加密，輸出檔不會保留密碼）" if self._password is not None else ""
        self.info.setText(f"共 {self._count} 頁{lock}")
        p = Path(path)
        self.out_edit.setText(str(p.parent / f"{p.stem}_分割"))
        self._update_mode()

    def browse_out_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "選擇輸出資料夾", self.out_edit.text())
        if d:
            self.out_edit.setText(d)

    # --- 模式 / 預覽 ------------------------------------------------------------
    def _mode(self) -> str:
        if self.rb_every.isChecked():
            return SPLIT_EVERY_N
        if self.rb_ranges.isChecked():
            return SPLIT_RANGES
        if self.rb_extract.isChecked():
            return SPLIT_EXTRACT
        return SPLIT_EACH

    def _ranges_text(self) -> str:
        mode = self._mode()
        if mode == SPLIT_RANGES:
            return self.ranges_edit.text()
        if mode == SPLIT_EXTRACT:
            return self.extract_edit.text()
        return ""

    def _update_mode(self, *_) -> None:
        mode = self._mode()
        self.every_spin.setEnabled(mode == SPLIT_EVERY_N)
        self.ranges_edit.setEnabled(mode == SPLIT_RANGES)
        self.extract_edit.setEnabled(mode == SPLIT_EXTRACT)
        self._update_preview()

    def _update_preview(self, *_) -> None:
        """即時顯示會產生幾個檔案，頁碼錯誤時提早提示。"""
        ok = False
        if not self._src:
            msg = ""
        else:
            mode, n = self._mode(), self._count
            try:
                if mode == SPLIT_EACH:
                    msg, ok = f"將產生 {n} 個檔案", True
                elif mode == SPLIT_EVERY_N:
                    k = self.every_spin.value()
                    msg, ok = f"將產生 {-(-n // k)} 個檔案", True
                elif not self._ranges_text().strip():
                    msg = "請輸入頁碼範圍"
                else:
                    groups = parse_range_groups(self._ranges_text(), n)
                    if mode == SPLIT_RANGES:
                        msg = f"將產生 {len(groups)} 個檔案"
                    else:
                        msg = f"將擷取 {sum(len(g) for g in groups)} 頁，合成 1 個檔案"
                    ok = True
            except PdfToolError as e:
                msg = f"⚠ {e}"
        self.preview.setText(msg)
        self.start_btn.setEnabled(ok)

    # --- 執行 -----------------------------------------------------------------
    def start(self) -> None:
        if not self._src:
            return
        out_dir = Path(self.out_edit.text().strip() or Path(self._src).parent)
        if out_dir.is_dir() and any(out_dir.glob("*.pdf")):
            ans = QMessageBox.question(
                self, "資料夾內已有 PDF",
                f"「{out_dir}」裡已經有 PDF 檔，同名檔案會被覆蓋。要繼續嗎？",
            )
            if ans != QMessageBox.StandardButton.Yes:
                return

        def done(outputs: list[Path]) -> None:
            show_done(self, f"已產生 {len(outputs)} 個檔案。\n{out_dir}",
                      file=outputs[0] if len(outputs) == 1 else None, folder=out_dir)

        self.run_task(
            done,
            split_pdf,
            self._src,
            out_dir,
            self._mode(),
            every_n=self.every_spin.value(),
            ranges=self._ranges_text(),
            password=self._password,
        )
