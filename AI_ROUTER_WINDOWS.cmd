@echo off
setlocal
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
where python >nul 2>&1 || (echo Python 3 is required. & exit /b 1)
python -X utf8 -m pip --disable-pip-version-check install -r requirements.txt || exit /b 1
python -X utf8 scripts/kilo_probe.py --all %*
exit /b %ERRORLEVEL%
