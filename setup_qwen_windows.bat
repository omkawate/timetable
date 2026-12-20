@echo off
setlocal
echo SmartSched - one-time Qwen2.5 1.5B setup
where ollama >nul 2>&1
if errorlevel 1 (
  echo Install Ollama from the official website, start Ollama, then run this file again.
  start "" https://ollama.com/download/windows
  pause
  exit /b 1
)
ollama pull qwen2.5:1.5b
if errorlevel 1 (
  echo Check that Ollama is running and your internet connection is available.
  pause
  exit /b 1
)
echo Ready. Open Smart Import and click Check model.
pause
