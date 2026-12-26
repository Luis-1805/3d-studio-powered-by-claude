@echo off
rem Startet die App. Fehlt sie, oeffnet sich das Studio in einem Edge-Fenster.
rem Der Rechenkern beendet sich eine Minute nach dem Schliessen selbst.
cd /d "%~dp0"
if exist "3D Studio Powered by Claude.exe" (start "" "3D Studio Powered by Claude.exe") else (start "" pythonw server.py --fenster)
