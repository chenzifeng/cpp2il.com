@echo off
setlocal
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
python -X utf8 -m pip --disable-pip-version-check install -r requirements.txt || exit /b 1
python -X utf8 .github/actions/seo-news/generate.py --config seo/news-config.json || exit /b 1
python -X utf8 scripts/site_build.py || exit /b 1
python -X utf8 scripts/validate_site.py || exit /b 1
exit /b 0
