@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist venv (
    echo [1/3] Tao moi truong ao Python...
    python -m venv venv
)
call venv\Scripts\activate
echo [2/3] Cai dat thu vien (lan dau se mat vai phut)...
pip install -r requirements.txt
echo [3/3] Khoi dong he thong...
python app.py
pause
