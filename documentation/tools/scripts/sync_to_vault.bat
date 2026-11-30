@echo off
title InnerLight Vault Sync
echo Starting InnerLight Vault Sync...
echo Watching Desktop for new/updated markdown files...
echo Press Ctrl+C to stop.
echo.
python "%~dp0sync_to_vault.py" --watch --interval 10
pause
