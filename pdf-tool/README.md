# PDF 合併分割工具（Windows）

一個可以完全離線使用的 PDF 合併／分割桌面程式，使用 Python + PySide6 + pypdf。
PDF 只在本機處理，不會上傳到任何地方。

## 功能

**合併**
- 拖入多個 PDF（或整個資料夾）
- 拖曳或用按鈕調整順序，也可依檔名排序
- 每個檔案可指定頁碼，例如 `1-3, 5, 8-`（雙擊項目設定）
- 可用檔名建立書籤，並保留原檔書籤

**分割**
- 每頁存成一個檔案
- 每 N 頁存成一個檔案
- 依範圍分割，例如 `1-5, 6-10, 11-`，每段一個檔案
- 擷取指定頁面，合成一個檔案
- 輸入時即時預覽會產生幾個檔案，頁碼打錯會馬上提示

**其他**
- 加密的 PDF 會詢問密碼（輸出檔不帶密碼）
- 背景處理加上進度條，可以中途取消
- 先寫暫存檔再取代，中途失敗不會留下壞檔
- 輸出檔被 PDF 閱讀器開著時，會顯示清楚的錯誤訊息

### 頁碼語法

| 寫法 | 意思 |
|---|---|
| `5` | 第 5 頁 |
| `1-3` | 第 1～3 頁 |
| `8-` | 第 8 頁到最後一頁 |
| `-3` | 第 1～3 頁 |
| `5-1` | 第 5 頁到第 1 頁（反向） |
| `1-3, 5` | 用逗號串接 |

全形數字和「，、～－」也可以用。

## 取得 exe

### 方法一：從 GitHub Actions 下載（不需要裝 Python）
每次 push `pdf-tool/` 底下的檔案，GitHub 都會自動在 Windows 上跑測試並打包：
1. 到 repo 的 **Actions** 分頁 → **Build PDF Tool (Windows)**
2. 點最新一次成功的執行 → 頁面最下方 **Artifacts** → 下載 `PDFTool-windows`
3. 解壓後得到 `PDFTool.exe`，可以直接執行

> 也可以在 Actions 頁面按 **Run workflow** 手動觸發。

### 方法二：自己在 Windows 上打包
1. 安裝 [Python 3.10 以上版本](https://www.python.org/downloads/)，安裝時勾選 *Add python.exe to PATH*
2. 雙擊 `build.bat`
3. 完成後執行檔在 `dist\PDFTool.exe`

### 開發時直接執行
```bat
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## 加到右鍵「傳送到」選單
1. 按 `Win + R`，輸入 `shell:sendto` 後按 Enter
2. 在開啟的資料夾裡，建立 `PDFTool.exe` 的捷徑
3. 之後在檔案總管選取 PDF → 右鍵 →「傳送到」→ PDFTool
   - 選**一個**檔案：直接開到「分割」分頁
   - 選**多個**檔案：直接放進「合併」清單

## 專案結構
```
pdf-tool/
├── main.py           # 程式進入點、主視窗
├── pdf_core.py       # 合併／分割核心邏輯（不依賴介面，可單獨測試）
├── worker.py         # QThread 背景作業
├── ui/
│   ├── common.py     # 共用元件：進度列、密碼詢問、完成對話框
│   ├── merge_tab.py  # 合併分頁
│   └── split_tab.py  # 分割分頁
├── tests/            # pytest：核心邏輯 + 介面冒煙測試
├── build.bat         # Windows 一鍵打包
└── requirements.txt
```

## 注意事項
- Windows Defender／SmartScreen 第一次執行未簽章的 exe 時，可能會跳出警告，請選「其他資訊 → 仍要執行」。若單位的資安政策不允許執行未簽章程式，請依規定申請。
- 套件授權：pypdf（BSD）、PySide6（LGPL）、cryptography（Apache/BSD），可以免費使用。
