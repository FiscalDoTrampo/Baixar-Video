@echo off
cd /d "%~dp0"

if not exist .venv (
    python -m venv .venv
)

call .venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium
uvicorn api:app --reload --host 127.0.0.1 --port 8000
pause
