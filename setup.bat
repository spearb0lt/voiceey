@echo off
rem One-time setup on Windows: creates .venv, installs dependencies,
rem downloads the default offline packs (Hindi, Bengali, English).
setlocal
cd /d "%~dp0"

set "PY="
for %%v in (3.12 3.11 3.13 3.10) do (
  if not defined PY ( py -%%v -c "1" >nul 2>nul && set "PY=py -%%v" )
)
if not defined PY ( python -c "import sys; sys.exit(not (3,10)<=sys.version_info[:2]<=(3,13))" >nul 2>nul && set "PY=python" )
if not defined PY (
  echo Python 3.10 to 3.13 is required. Install it from https://www.python.org/downloads/
  pause & exit /b 1
)
echo Using %PY%

if not exist .venv\Scripts\python.exe ( %PY% -m venv .venv || ( pause & exit /b 1 ) )
set "VPY=.venv\Scripts\python.exe"

%VPY% -m pip install --upgrade pip || ( pause & exit /b 1 )
rem CPU build of PyTorch (small and fast enough for these voices).
%VPY% -m pip install torch --index-url https://download.pytorch.org/whl/cpu || ( pause & exit /b 1 )
%VPY% -m pip install -r requirements.txt || ( pause & exit /b 1 )

echo.
echo Downloading default offline packs (about 145 MB each)...
%VPY% -m voiceey.cli download hin ben eng

echo.
echo Setup finished. Run start.bat to launch Voiceey.
pause
