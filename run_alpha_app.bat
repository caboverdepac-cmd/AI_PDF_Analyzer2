@echo off
cd /d C:\AI_PDF_Analyzer
if exist ".venv\Scripts\activate.bat" (
call ".venv\Scripts\activate.bat"
) else (
call "venv\Scripts\activate.bat"
)
streamlit run app.py
pause