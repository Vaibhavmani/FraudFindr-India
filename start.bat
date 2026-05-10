@echo off
echo ========================================
echo FraudFindr India - Starter
echo ========================================

echo Checking for existing processes...

:: Killing old processes on port 8000
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8000 ^| findstr LISTENING') do (
    echo Closing old backend process PID %%a...
    taskkill /F /PID %%a >nul 2>&1
)

:: Killing old processes on port 5173
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :5173 ^| findstr LISTENING') do (
    echo Closing old frontend process PID %%a...
    taskkill /F /PID %%a >nul 2>&1
)

echo Starting Backend...
start cmd /k "cd backend && .\venv\Scripts\activate && python main.py"

echo Starting Frontend...
start cmd /k "cd frontend && npm.cmd run dev"

echo ========================================
echo Project RESTARTED! 
echo Frontend: http://localhost:5173
echo API Docs: http://localhost:8000/docs
echo ========================================
pause
