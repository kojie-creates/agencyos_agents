@echo off
title Vault Sync
echo Starting AgencyOS Agents Vault Sync...
echo Watching Folder for new/updated markdown files...
echo Press Ctrl+C to stop.
echo.
python "%~dp0sync_to_vault.py" --watch --interval 10
pause
