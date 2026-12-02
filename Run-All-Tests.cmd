@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set HF_HOME=F:\LocalLLM\huggingface
set HF_HUB_CACHE=F:\LocalLLM\huggingface\hub
py -3 -u "F:\LocalLLM\experiment\run_suite.py"
pause
