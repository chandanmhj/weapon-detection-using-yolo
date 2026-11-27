@echo off
cd /d "%~dp0"
if not exist backend\.venv (
  python -m venv backend\.venv
  backend\.venv\Scripts\pip install -r backend\requirements.txt
)
if not exist frontend\node_modules ( pushd frontend & call npm install & popd )
start "SmartVision backend" cmd /k "cd backend && .venv\Scripts\python app.py"
cd frontend && npm run dev
