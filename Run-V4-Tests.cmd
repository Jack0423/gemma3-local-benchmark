@echo off
cd /d "%~dp0"
set PYTHONDONTWRITEBYTECODE=1
python -B -X utf8 -u experiment\v4\run_v4.py
exit /b %errorlevel%
