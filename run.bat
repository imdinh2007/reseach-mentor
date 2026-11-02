@echo off
setlocal EnableExtensions
cd /d "%~dp0"

rem Pick an installed Python and require version 3.12 or newer.
set "PY="
if defined PYTHON (
  for %%P in ("%PYTHON%") do set "PY=%%~P"
  set "PY_KIND=path"
  call :run_python -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>&1
  if errorlevel 1 goto :bad_python
) else (
  py -3 -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>&1
  if not errorlevel 1 (
    set "PY=py -3"
    set "PY_KIND=command"
  )
  if not defined PY (
    python -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>&1
    if not errorlevel 1 (
      set "PY=python"
      set "PY_KIND=command"
    )
  )
  if not defined PY goto :no_python
)
if "%PY_KIND%"=="path" (
  for /f "delims=" %%V in ('""%PY%" -c "import sys; print('.'.join(map(str, sys.version_info[:3])))""') do set "PY_VERSION=%%V"
) else (
  for /f "delims=" %%V in ('%PY% -c "import sys; print('.'.join(map(str, sys.version_info[:3])))"') do set "PY_VERSION=%%V"
)
echo Using %PY% (Python %PY_VERSION%).

if not exist ".venv\Scripts\python.exe" (
  if exist ".venv" (
    echo The existing .venv has no executable Python. Delete .venv and run this script again. 1>&2
    exit /b 1
  )
  call :run_python -m venv .venv
  if errorlevel 1 (
    echo Could not create .venv. Install Python 3.12 or newer and try again. 1>&2
    exit /b 1
  )
)
".venv\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>&1
if errorlevel 1 (
  echo The Python in .venv is older than 3.12. Delete .venv and run this script again. 1>&2
  exit /b 1
)

set "NEEDS_INSTALL=0"
if not exist ".venv\.mentor-requirements.txt" set "NEEDS_INSTALL=1"
if exist ".venv\.mentor-requirements.txt" fc /b requirements.txt .venv\.mentor-requirements.txt >nul 2>&1
if errorlevel 1 set "NEEDS_INSTALL=1"
if "%NEEDS_INSTALL%"=="1" (
  ".venv\Scripts\python.exe" -m pip --version >nul 2>&1
  if not errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 exit /b 1
  ) else (
    where uv >nul 2>&1
    if errorlevel 1 (
      echo Cannot install dependencies: pip is unavailable in .venv and uv is not installed. 1>&2
      exit /b 1
    )
    uv pip install --python .venv\Scripts\python.exe -r requirements.txt
    if errorlevel 1 exit /b 1
  )
  copy /y requirements.txt .venv\.mentor-requirements.txt >nul
  if errorlevel 1 exit /b 1
) else echo Dependencies up to date.

rem Match the app's dotenv precedence and parsing; emit no key text.
".venv\Scripts\python.exe" -c "import os,sys; exec('try:\n from dotenv import load_dotenv\n load_dotenv(\'.env\', override=False)\n names=(\'DEEPSEEK_API_KEY\',\'ANTHROPIC_API_KEY\')\n usable=any(os.environ.get(n,\'\').strip() not in (\'\',\'your-key-here\') for n in names)\nexcept Exception:\n usable=False\nsys.exit(0 if usable else 1)')" >nul 2>&1
if errorlevel 1 echo No AI key found. The app still opens; you can paste a key in the sidebar. See .env.example.

if not defined HOST set "HOST=127.0.0.1"
if not defined PORT set "PORT=8501"
if "%PORT:~0,1%"=="0" goto :bad_port
if "%PORT:~5,1%" NEQ "" goto :bad_port
for /f "delims=0123456789" %%A in ("%PORT%") do (
  echo PORT must be a number from 1 to 65535. 1>&2
  exit /b 1
)
if "%PORT%"=="" (
  echo PORT must be a number from 1 to 65535. 1>&2
  exit /b 1
)
set /a PORT_NUMBER=%PORT% 2>nul
if %PORT_NUMBER% LSS 1 goto :bad_port
if %PORT_NUMBER% GTR 65535 goto :bad_port
if not "%HOST%"=="127.0.0.1" if /i not "%HOST%"=="localhost" if not "%HOST%"=="::1" echo Warning: other devices on the network can use the app and spend your API key. 1>&2
echo Open http://%HOST%:%PORT% in your browser.
".venv\Scripts\streamlit.exe" run app.py --server.address %HOST% --server.port %PORT% %*
exit /b %errorlevel%

:bad_python
echo PYTHON must point to Python 3.12 or newer. 1>&2
exit /b 1
:no_python
echo Research Paper Mentor needs Python 3.12 or newer. Install it from python.org or your package manager, or set PYTHON=C:\path\to\python.exe 1>&2
exit /b 1
:bad_port
echo PORT must be a number from 1 to 65535 with no leading zeros. 1>&2
exit /b 1
:run_python
if "%PY_KIND%"=="path" (
  "%PY%" %*
) else (
  %PY% %*
)
exit /b %errorlevel%
