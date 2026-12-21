@echo off
cd /d "%~dp0"
python -B -X utf8 -u experiment\v4\audit_v4.py
exit /b %errorlevel%
