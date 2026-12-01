"""兩個分頁共用的元件與小工具。"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, Optional

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pdf_core import PasswordRequired, PdfToolError, page_count
from worker import Worker


def collect_pdfs(paths: Iterable[str]) -> list[str]:
    """展開拖進來的路徑：資料夾會取出其中的 PDF（依檔名排序），其他檔案只留 .pdf。"""
    result: list[str] = []
    for p in paths:
        path = Path(p)
        if path.is_dir():
            result.extend(str(f) for f in sorted(path.iterdir(), key=lambda x: x.name.lower())
                          if f.is_file() and f.suffix.lower() == ".pdf")
        elif path.is_file() and path.suffix.lower() == ".pdf":
            result.append(str(path))
    return result


def open_with_password(parent: QWidget, path: str) -> Optional[tuple[int, Optional[str]]]:
    """取得頁數；遇到加密檔就詢問密碼。使用者取消或檔案壞掉時回傳 None。"""
    password: Optional[str] = None
    name = Path(path).name
    while True:
        try:
            return page_count(path, password), password
        except PasswordRequired:
            prompt = f"「{name}」已加密，請輸入密碼：" if password is None else f"「{name}」密碼錯誤，請重新輸入："
            text, ok = QInputDialog.getText(parent, "需要密碼", prompt, QLineEdit.EchoMode.Password)
            if not ok:
                return None
            password = text
        except PdfToolError as e:
            QMessageBox.warning(parent, "無法開啟", str(e))
            return None


def show_done(parent: QWidget, text: str, file: Optional[Path] = None, folder: Optional[Path] = None) -> None:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Information)
    box.setWindowTitle("完成")
    box.setText(text)
    open_file = box.addButton("開啟檔案", QMessageBox.ButtonRole.ActionRole) if file else None
    open_folder = box.addButton("開啟資料夾", QMessageBox.ButtonRole.ActionRole) if folder else None
    box.addButton("關閉", QMessageBox.ButtonRole.RejectRole)
    box.exec()
    clicked = box.clickedButton()
    if file and clicked is open_file:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(file)))
    elif folder and clicked is open_folder:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))


class TaskTab(QWidget):
    """有「輸入區 + 進度列 + 取消鈕」的分頁基底類別。

    子類別把自己的元件放進 self.controls（作業中會整塊停用）。
    """

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.controls = QWidget()

        self.status = QLabel("就緒")
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(True)
        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel)

        bottom = QHBoxLayout()
        bottom.addWidget(self.progress_bar, 1)
        bottom.addWidget(self.cancel_btn)

        layout = QVBoxLayout(self)
        layout.addWidget(self.controls, 1)
        layout.addWidget(self.status)
        layout.addLayout(bottom)

        self._worker: Optional[Worker] = None
        self._on_success = None

    # --- 背景作業 -----------------------------------------------------------
    def is_busy(self) -> bool:
        return self._worker is not None

    def run_task(self, on_success, fn, *args, **kwargs) -> None:
        if self._worker is not None:
            return
        self._on_success = on_success
        self._worker = Worker(fn, *args, **kwargs)
        self._worker.progress.connect(self._on_progress)
        self._worker.succeeded.connect(self._on_succeeded)
        self._worker.failed.connect(self._on_failed)
        self._worker.cancelled.connect(self._on_cancelled)
        self._worker.finished.connect(self._on_finished)
        self._set_busy(True)
        self.progress_bar.setValue(0)
        self.status.setText("處理中…")
        self._worker.start()

    def wait_for_task(self) -> None:
        """關閉視窗前呼叫：要求中止並等待背景作業結束。"""
        if self._worker is not None:
            self._worker.requestInterruption()
            self._worker.wait()

    def _cancel(self) -> None:
        if self._worker is not None:
            self._worker.requestInterruption()
            self.status.setText("取消中…")

    def _set_busy(self, busy: bool) -> None:
        self.controls.setEnabled(not busy)
        self.cancel_btn.setEnabled(busy)

    def _on_progress(self, done: int, total: int, message: str) -> None:
        self.progress_bar.setMaximum(max(total, 1))
        self.progress_bar.setValue(done)
        self.status.setText(message)

    def _on_succeeded(self, result) -> None:
        self.progress_bar.setValue(self.progress_bar.maximum())
        self.status.setText("完成")
        if self._on_success:
            self._on_success(result)

    def _on_failed(self, message: str) -> None:
        self.status.setText("失敗")
        QMessageBox.warning(self, "發生錯誤", message)

    def _on_cancelled(self) -> None:
        self.progress_bar.setValue(0)
        self.status.setText("已取消")

    def _on_finished(self) -> None:
        self._worker.deleteLater()
        self._worker = None
        self._set_busy(False)
