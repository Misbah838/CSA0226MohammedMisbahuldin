#!/usr/bin/env bash
set -euo pipefail

echo "Installing Python dependencies..."
pip install -r requirements.txt

echo "Compiling C Smart Parking Engine shared library with GCC..."
gcc -O2 -shared -fPIC c_engine/parking.c c_engine/parking_engine.c -o c_engine/libparking_engine.so -lm

echo "Compiling standalone C verification binary..."
gcc -O2 c_engine/parking.c c_engine/parking_engine.c c_engine/main.c -o c_engine/parking_cli -lm
./c_engine/parking_cli

echo "Build complete."
