@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (set "EXAM_PY=python") else (set "EXAM_PY=py -3")
%EXAM_PY% -c "import pymupdf" >nul 2>&1
if errorlevel 1 (
    %EXAM_PY% -m pip install -r requirements.txt
    if errorlevel 1 goto failed
)
%EXAM_PY% server.py %*
if not errorlevel 1 exit /b 0
:failed
echo Gagal menjalankan Exam Flashcard. Periksa pesan di atas.
pause
exit /b 1

