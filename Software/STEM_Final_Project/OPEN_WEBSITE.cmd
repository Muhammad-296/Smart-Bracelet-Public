@echo off
if not defined STEM_DASHBOARD_URL (
    echo Set STEM_DASHBOARD_URL for the hosted dashboard, or run START_FIREBASE_WEB.cmd for local preview.
    exit /b 2
)
start "" "%STEM_DASHBOARD_URL%"

