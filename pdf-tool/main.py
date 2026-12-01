"""PDF 合併分割工具 — 程式進入點。

用法：
    python main.py                    # 開啟視窗
    python main.py a.pdf b.pdf ...    # 多個檔案 → 直接放進「合併」清單
    python main.py a.pdf              # 單一檔案 → 直接開到「分割」分頁
（打包成 exe 後，放進 Windows「傳送到」選單即可右鍵使用，見 README）
"""
from __future__ import annotations

import sys
from pathlib import Path

# 讓「從任何目錄執行 python pdf-tool/main.py」也找得到同層模組
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication, QMainWindow, QTabWidget  # noqa: E402

from ui.common import collect_pdfs  # noqa: E402
from ui.merge_tab import MergeTab  # noqa: E402
from ui.split_tab import SplitTab  # noqa: E402

APP_NAME = "PDF 合併分割工具"
APP_VERSION = "1.0.0"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.resize(820, 560)

        self.merge_tab = MergeTab()
        self.split_tab = SplitTab()
        self.tabs = QTabWidget()
        self.tabs.addTab(self.merge_tab, "合併")
        self.tabs.addTab(self.split_tab, "分割")
        self.setCentralWidget(self.tabs)

    def open_files(self, paths: list[str]) -> None:
        files = collect_pdfs(paths)
        if len(files) == 1:
            self.tabs.setCurrentWidget(self.split_tab)
            self.split_tab.set_source(files[0])
        elif files:
            self.tabs.setCurrentWidget(self.merge_tab)
            self.merge_tab.add_files(files)

    def closeEvent(self, event):
        self.merge_tab.wait_for_task()
        self.split_tab.wait_for_task()
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    if sys.platform == "win32":
        app.setFont(QFont("Microsoft JhengHei UI", 10))

    win = MainWindow()
    win.show()
    if len(sys.argv) > 1:
        # 等視窗顯示後再載入（可能會跳出密碼對話框）
        QTimer.singleShot(0, lambda: win.open_files(sys.argv[1:]))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
