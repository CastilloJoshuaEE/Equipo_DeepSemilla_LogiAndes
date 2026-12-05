@echo off
setlocal
if not exist .venv (
    python -m venv .venv
)
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
if not exist .env (
    copy .env.example .env
    echo Configure GOOGLE_API_KEY en el archivo .env y vuelva a ejecutar este archivo.
    pause
    exit /b 1
)
streamlit run app.py
pause
