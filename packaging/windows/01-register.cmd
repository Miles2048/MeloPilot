@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
set "EXE=%~dp0MeloPilot.exe"
"%EXE%" --doctor
if errorlevel 1 goto failed
echo Keep this folder in its current location after registering.
echo 1. Codex
echo 2. Claude Code
echo 3. Show manual setup
choice /c 123 /m "Select client"
if errorlevel 3 goto manual
if errorlevel 2 goto claude
where codex >nul 2>&1 || goto manual
call codex mcp get melopilot >nul 2>&1
if not errorlevel 1 goto existing
call codex mcp add melopilot -- "%EXE%" --web --manage
if errorlevel 1 goto failed
goto done
:claude
where claude >nul 2>&1 || goto manual
call claude mcp get melopilot >nul 2>&1
if not errorlevel 1 goto existing
call claude mcp add --transport stdio --scope user melopilot -- "%EXE%" --web --manage
if errorlevel 1 goto failed
goto done
:existing
echo Existing registration kept. Check its executable path.
:manual
echo Executable: "%EXE%"
echo Arguments: --web --manage
goto end
:done
echo Registered. Run 02-login.cmd and restart your client.
:end
pause
exit /b 0
:failed
echo Registration failed. Check the messages above.
pause
exit /b 1
