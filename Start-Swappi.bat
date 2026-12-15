@echo off
setlocal
cd /d "%~dp0"
set "DJANGO_SETTINGS_MODULE=swappi.demo_settings"
set "PY=.demo-env\Scripts\python.exe"
if exist "%PY%" goto install
echo Creating a local Python environment...
py -3.14 -m venv .demo-env
if errorlevel 1 python -m venv .demo-env
if not exist "%PY%" goto failed
:install
if exist "wheels\" (
  "%PY%" -m pip install --disable-pip-version-check --no-index --find-links=wheels --quiet -r requirements.txt
) else (
  "%PY%" -m pip install --disable-pip-version-check --quiet -r requirements.txt
)
if errorlevel 1 goto failed
if not exist ".sample-data" mkdir ".sample-data"
"%PY%" manage.py migrate --noinput
if errorlevel 1 goto failed
"%PY%" manage.py load_presentation
if errorlevel 1 goto failed
"%PY%" manage.py check
if errorlevel 1 goto failed
if /i "%~1"=="check" exit /b 0
echo Student login: http://127.0.0.1:8000/login/
echo Staff login: http://127.0.0.1:8000/staff/login/
echo Keep this window open. Press Ctrl+C to stop.
"%PY%" manage.py runserver 127.0.0.1:8000 --noreload
if not errorlevel 1 exit /b 0
:failed
echo Setup stopped. Use 64-bit Python 3.14 and check the error above.
if /i not "%~1"=="check" pause
exit /b 1
