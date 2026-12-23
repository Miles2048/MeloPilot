@echo off
setlocal
set "EXE=%~dp0MeloPilot.exe"
echo Current policy
"%EXE%" --show-mode
echo 1 Safe - confirm all writes
echo 2 Smart - confirm removals
echo 3 Auto - no local confirmation for any supported write
echo 4 Cancel
choice /c 1234 /m "Choose policy"
if errorlevel 4 exit /b
if errorlevel 3 goto auto
if errorlevel 2 goto smart
if not errorlevel 1 exit /b
"%EXE%" --set-mode safe
goto end
:smart
"%EXE%" --set-mode smart
goto end
:auto
choice /m "Allow all connected management clients to edit playlists without a MeloPilot prompt"
if not "%errorlevel%"=="1" exit /b
"%EXE%" --set-mode auto
:end
pause
