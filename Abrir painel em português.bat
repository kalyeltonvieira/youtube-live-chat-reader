@echo off
title Leitor de chat do YouTube
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Nao encontrei o Python do projeto em .venv.
  echo Abra a pasta do projeto e confira a instalacao.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m youtube_live_chat_reader.web_ui
pause
