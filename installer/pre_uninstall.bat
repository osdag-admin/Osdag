@echo off
setlocal

"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%PREFIX%\remove_shortcuts.ps1" -InstallDir "%PREFIX%"

rem Remove the launcher log written by launch.vbs
if exist "%TEMP%\osdag_launch.log" del /f /q "%TEMP%\osdag_launch.log" >nul 2>&1

endlocal
exit /b 0