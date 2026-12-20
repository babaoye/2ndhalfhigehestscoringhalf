@echo off
rem Saves Sportradar results for every finished game in the SportyBet price archive (sr_results.py).
cd /d "%~dp0"
echo ==== %date% %time% >> sr_results_log.txt
"C:\Users\USER\AppData\Local\Programs\Python\Python310\python.exe" -u sr_results.py >> sr_results_log.txt 2>&1
