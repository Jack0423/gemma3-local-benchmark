@echo off
set HF_HOME=F:\LocalLLM\huggingface
set HF_HUB_CACHE=F:\LocalLLM\huggingface\hub
"F:\LocalLLM\llama.cpp\llama.exe" download -hf bartowski/google_gemma-3-12b-it-GGUF:Q4_K_M --no-mmproj
if errorlevel 1 goto end
"F:\LocalLLM\llama.cpp\llama.exe" download -hf bartowski/google_gemma-3-12b-it-GGUF:Q8_0 --no-mmproj
if errorlevel 1 goto end
"F:\LocalLLM\llama.cpp\llama.exe" download -hf bartowski/google_gemma-3-27b-it-GGUF:IQ3_M --no-mmproj
:end
pause
