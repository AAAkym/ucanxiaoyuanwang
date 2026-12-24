@echo off
cd /d "%~dp0packages\api"
set "HOST=127.0.0.1"
set "PORT=3000"
curl.exe -fsS http://127.0.0.1:3000/api/registry/index >nul 2>nul
if not errorlevel 1 goto open
if not exist dist\server.js goto setup
if not exist ..\desktop-shell\dist\index.html goto setup
if not exist ..\mobile-shell\dist\index.html goto setup
start "Campus LAN" /min node dist/server.js
for /l %%i in (1,1,15) do (
 timeout /t 1 /nobreak >nul
 curl.exe -fs http://127.0.0.1:3000/api/registry/index >nul && goto open
)
echo Startup failed. Check port 3000.
pause
exit /b 1
:open
start "" "http://127.0.0.1:3000/?site=site-huel-zhengdong"
exit /b 0
:setup
echo First run: use pnpm install --frozen-lockfile and pnpm build in the repository root.
pause
exit /b 1
