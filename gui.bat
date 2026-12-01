@echo off
cd /d "%~dp0"
where pyw >nul 2>&1 && (start "" pyw -3 gui.py & goto :eof)
where pythonw >nul 2>&1 && (start "" pythonw gui.py & goto :eof)
python gui.py
