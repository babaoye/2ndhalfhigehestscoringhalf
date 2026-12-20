@echo off
rem Saves every SportyBet market and price for games in the next 14 hours (sporty_archive.py).
cd /d "%~dp0"
echo ==== %date% %time% >> sporty_archive_log.txt
"C:\Users\USER\AppData\Local\Programs\Python\Python310\python.exe" -u sporty_archive.py >> sporty_archive_log.txt 2>&1
