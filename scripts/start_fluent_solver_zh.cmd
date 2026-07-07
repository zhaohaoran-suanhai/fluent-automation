@echo off
set "LANG=zh"
set "LC_ALL=zh_CN.UTF-8"
set "ANSYS_LANG=zh"
set "AWP_LANG=zh"
if not defined FLUENT_EXE set "FLUENT_EXE=fluent.exe"
cd /d "%~dp0.."
start "" "%FLUENT_EXE%" 3ddp -t4
