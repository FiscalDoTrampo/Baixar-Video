@echo off
cd /d %~dp0

if not exist .venv (
    echo Criando ambiente virtual...
    python -m venv .venv
)

echo Ativando ambiente virtual...
call .venv\Scripts\activate

echo Instalando dependencias...
pip install -r requirements.txt

echo Instalando navegador interno para busca de videos...
python -m playwright install chromium

echo Iniciando aplicativo...
streamlit run app.py

pause
