@ECHO OFF
SETLOCAL

REM Keep this launcher free of operator-controlled command interpolation.
PowerShell -NoProfile -File "%~dpn0.ps1"
EXIT /B %ERRORLEVEL%
