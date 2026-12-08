# Smart Parking Management System Using C Programming

A complete, modern, full-stack **Smart Parking Management System** built for a **College C Programming Capstone Project**. The core parking logic—slot allocation, duplicate vehicle checking, entry/exit processing, reservations, maintenance flags, statistics, and fee calculation—is implemented in **modular C** compiled with **GCC** into a native shared library and integrated with **Python FastAPI**, **SQLite**, and a responsive futuristic smart-city web UI.

---

## Architecture Overview

- **C Core Engine (`c_engine/`):**
  - `parking.h` / `parking.c`: Struct definitions (`ParkingSlot`, `FeeConfig`, `ParkingStats`, `ParkingSystem`), registration normalization & validation, zone mapping, duration computation, and snapshot file handling.
  - `parking_engine.h` / `parking_engine.c`: Core business logic (`initialize_parking`, `get_available_slots`, `allocate_slot`, `vehicle_entry`, `vehicle_exit`, `calculate_parking_fee`, `check_vehicle_exists`, `release_slot`, `get_parking_statistics`, `reserve_slot`).
  - `main.c`: Standalone C CLI self-test executable.
- **Python FastAPI + ctypes Bridge (`app/`):**
  - `c_bridge.py`: Thread-safe `ctypes` wrapper calling the compiled `.dll` (Windows) or `.so` (Linux) shared library.
  - `database.py`: SQLite persistence (`parking_slots`, `vehicles`, `parking_transactions`, `reservations`, `system_config`) with automatic initialization and C-engine state rehydration across restarts.
  - `routes.py` & `models.py`: RESTful API endpoints and Pydantic request validation.
  - `main.py`: FastAPI application serving API routes, static assets, and Jinja2 HTML pages.
- **Frontend (`templates/` & `static/`):**
  - 8 full-featured pages: Home (`/`), Live Dashboard (`/dashboard`), Parking Slot Visualization (`/parking-slots`), Vehicle Entry (`/vehicle-entry`), Vehicle Exit & Fee Calculator (`/vehicle-exit`), Vehicle Management (`/vehicle-management`), Parking History (`/parking-history`), and Admin Dashboard (`/admin`).
  - Animated smart-city parking canvas, SVG digital twin garage, responsive CSS glassmorphism UI.

---

## Local Setup & Run Instructions

### 1. Prerequisites
- **Python 3.11+**
- **GCC** (MinGW-w64 / WinLibs on Windows, or `gcc` on Linux/macOS)

### 2. Install Python Dependencies
```bash
pip install -r requirements.txt
```

### 3. Compile the C Engine
**On Linux / macOS:**
```bash
gcc -O2 -shared -fPIC c_engine/parking.c c_engine/parking_engine.c -o c_engine/libparking_engine.so -lm
gcc -O2 c_engine/parking.c c_engine/parking_engine.c c_engine/main.c -o c_engine/parking_cli -lm
./c_engine/parking_cli
```

**On Windows (PowerShell / CMD):**
```bat
build_windows.bat
```

### 4. Run Tests
```bash
pytest -v
```

### 5. Start the Web Application
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
Open `http://127.0.0.1:8000` in your browser.

**Demo Admin Credentials:** `admin` / `smartpark2026` *(demonstration authentication for academic showcase only, not production-grade security)*.

---

## GitHub Setup Instructions

```bash
cd smart-parking-management
git init
git add .
git commit -m "Initial commit: Smart Parking Management System using C Programming"
git branch -M main
git remote add origin https://github.com/<your-username>/smart-parking-management.git
git push -u origin main
```

---

## Render Deployment Instructions

This repository includes `render.yaml` and `build.sh` for one-click deployment on Render:

1. Push the project to a public or private GitHub repository.
2. Log in to [Render](https://render.com) and click **New +** -> **Blueprint** (or **Web Service**).
3. Connect your GitHub repository.
4. Render automatically reads `render.yaml`:
   - **Build Command:** `bash build.sh` (installs Python packages and compiles `c_engine/libparking_engine.so` using GCC on Render's Linux environment).
   - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/api/health`
5. Click **Apply** / **Deploy Web Service**. Once the build finishes, Render will provide your live `https://<service-name>.onrender.com` URL.

> **Note on Persistence on Render Free Tier:** Ephemeral `/tmp/smart_parking.db` is configured in `render.yaml` for free-tier compatibility; for permanent cloud storage across redeploys, attach a Render Persistent Disk and point `PARKING_DB_PATH` to the mounted disk path.
