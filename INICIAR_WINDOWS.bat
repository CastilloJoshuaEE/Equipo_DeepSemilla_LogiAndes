@echo off
cd /d "%~dp0"
if not exist .venv python -m venv .venv
call .venv\Scripts\activate
pip install -r backend\requirements.txt
if not exist backend\.env (
  copy backend\.env.example backend\.env
  echo Configure GOOGLE_API_KEY en backend\.env y vuelva a ejecutar.
  pause
  exit /b 1
)
pushd backend
python scripts\build_assets.py
start "LogiAndes API" uvicorn app.main:app --port 8000
popd
pushd frontend
if not exist node_modules call npm install
call npm start -- --open
popd
pause
