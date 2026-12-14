@echo off
rem Launcher for Windows Task Scheduler: runs the digest and appends output to digest_log.txt
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
echo ==== %date% %time% ==== >> digest_log.txt
python digest.py >> digest_log.txt 2>&1
