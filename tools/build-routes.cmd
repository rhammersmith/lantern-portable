@echo off
rem Build a routing graph with the bundled Java. Usage: build-routes.cmd REGION.osm.pbf [name] [java-heap]
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0app\tools\build-routes.ps1" %*
exit /b %ERRORLEVEL%
