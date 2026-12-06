@echo off
rem Runs once as administrator at the end of the unattended Windows setup (LLNG-362).
powershell -NoProfile -ExecutionPolicy Bypass -File C:\OEM\setup-lab.ps1 > C:\OEM\setup-lab.log 2>&1
