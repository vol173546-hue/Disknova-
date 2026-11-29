@echo off
setlocal
python -m pip install -r backend\requirements.txt pyinstaller
call npm ci || exit /b 1
call npm run dist:win
