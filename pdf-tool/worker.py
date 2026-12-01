"""在背景執行緒執行 PDF 作業，避免大檔案處理時介面卡住。"""
from __future__ import annotations

import traceback

from PySide6.QtCore import QThread, Signal

from pdf_core import Cancelled, PdfToolError


class Worker(QThread):
    progress = Signal(int, int, str)   # done, total, message
    succeeded = Signal(object)         # 作業函式的回傳值
    failed = Signal(str)               # 錯誤訊息
    cancelled = Signal()

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self) -> None:
        try:
            result = self._fn(
                *self._args,
                progress=self.progress.emit,
                is_cancelled=self.isInterruptionRequested,
                **self._kwargs,
            )
        except Cancelled:
            self.cancelled.emit()
        except PdfToolError as e:
            self.failed.emit(str(e))
        except Exception as e:  # 未預期錯誤：附上細節方便回報
            traceback.print_exc()
            self.failed.emit(f"發生未預期的錯誤：\n{e!r}")
        else:
            self.succeeded.emit(result)
