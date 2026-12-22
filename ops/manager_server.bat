@echo off
setlocal
set "WSL_DIR=/home/valpidian/SCAN-PROD"
set "CMD=%*"
if "%CMD%"=="" set "CMD=help"
wsl.exe -e bash -lc "cd %WSL_DIR% && ./ops/manager_server.sh %CMD%"
exit /b %errorlevel%
