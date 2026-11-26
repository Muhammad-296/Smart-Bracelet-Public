@echo off
cd /d "%~dp0"
call TRAIN_ONCE.cmd --force
pause
