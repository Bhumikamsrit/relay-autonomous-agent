@echo off
setlocal
cd /d "%~dp0"
where ollama >nul 2>nul
if errorlevel 1 (
  echo Install Ollama from https://ollama.com/download/windows and reopen this file.
  goto end
)
set "OLLAMA_HOST=127.0.0.1:11434"
ollama list >nul 2>nul
if errorlevel 1 (
  echo Start the Ollama app or run ollama serve in another terminal, then retry.
  goto end
)
set "RELAY_MODEL_NAME=qwen2.5:3b"
if not "%~1"=="" set "RELAY_MODEL_NAME=%~1"
ollama show "%RELAY_MODEL_NAME%" >nul 2>nul
if errorlevel 1 (
  echo Model not downloaded. Run: ollama pull %RELAY_MODEL_NAME%
  goto end
)
set "RELAY_MODEL_URL=http://127.0.0.1:11434/v1/chat/completions"
set "RELAY_MODEL_KEY="
set "RELAY_MODEL_LABEL=Ollama local - %RELAY_MODEL_NAME%"
set "RELAY_MODEL_TIMEOUT=120"
echo Open http://127.0.0.1:8000 and select Model - Ollama local.
where py >nul 2>nul
if errorlevel 1 (
  python -m relay.server
) else (
  py -m relay.server
)
:end
pause
endlocal
