@echo off
chcp 65001 >nul
REM 在 Windows 上打包成單一 exe：雙擊執行或在 cmd 輸入 build.bat
cd /d "%~dp0"
if not exist venv (
    python -m venv venv || goto :error
)
call venv\Scripts\activate.bat
pip install -r requirements.txt pyinstaller pytest || goto :error
python -m pytest -q || goto :error
pyinstaller --noconfirm --onefile --windowed --name PDFTool main.py || goto :error
echo.
echo 完成！執行檔在 dist\PDFTool.exe
pause
exit /b 0

:error
echo.
echo 打包失敗，請看上方錯誤訊息
pause
exit /b 1
