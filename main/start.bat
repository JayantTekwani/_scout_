@echo off
setlocal

set "ROOT=%~dp0"
set "APP_DIR=%ROOT%sentinel_rag"
set "VENV_DIR=%APP_DIR%\.venv"
set "PYTHON_EXE="

where py >nul 2>nul
if %errorlevel%==0 (
  py -3.11 -c "import sys" >nul 2>nul
  if %errorlevel%==0 (
    set "PYTHON_EXE=py -3.11"
  ) else (
    py -3.10 -c "import sys" >nul 2>nul
    if %errorlevel%==0 (
      set "PYTHON_EXE=py -3.10"
    ) else (
      set "PYTHON_EXE=py -3"
    )
  )
) else (
  where python >nul 2>nul
  if %errorlevel%==0 (
    set "PYTHON_EXE=python"
  )
)

if "%PYTHON_EXE%"=="" (
  echo Python was not found.
  echo Install Python 3.11 and make sure it is added to PATH.
  pause
  exit /b 1
)

if not exist "%VENV_DIR%\Scripts\python.exe" (
  echo Creating virtual environment...
  call %PYTHON_EXE% -m venv "%VENV_DIR%"
  if errorlevel 1 (
    echo Failed to create virtual environment.
    pause
    exit /b 1
  )
)

echo Installing dependencies...
call "%VENV_DIR%\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 (
  echo Failed to upgrade pip.
  pause
  exit /b 1
)

call "%VENV_DIR%\Scripts\python.exe" -m pip install -r "%APP_DIR%\requirements.txt"
if errorlevel 1 (
  echo Dependency installation failed.
  echo If the error mentions faiss-cpu, this Windows machine may need WSL or a different Python setup.
  pause
  exit /b 1
)

echo Starting SCOUT backend...
start "SCOUT Backend" cmd /k "cd /d \"%APP_DIR%\" && \"%VENV_DIR%\Scripts\python.exe\" api_server.py"

timeout /t 3 >nul

echo Opening frontend...
start "" "%ROOT%site\index.html"

echo SCOUT should now be starting.
echo Keep the backend window open while using the site.
pause
