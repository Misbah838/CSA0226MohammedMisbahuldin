@echo off
echo Compiling C Smart Parking Engine for Windows...
gcc -O2 -shared -DPARKING_EXPORTS c_engine\parking.c c_engine\parking_engine.c -o c_engine\parking_engine.dll -lm
if %errorlevel% neq 0 exit /b %errorlevel%

gcc -O2 c_engine\parking.c c_engine\parking_engine.c c_engine\main.c -o c_engine\parking_cli.exe -lm
if %errorlevel% neq 0 exit /b %errorlevel%

echo Running C Core Engine CLI Self-Test...
c_engine\parking_cli.exe
