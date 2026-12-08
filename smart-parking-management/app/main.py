import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.c_bridge import CParkingEngineBridge
from app.database import ParkingDatabase
from app.routes import router as api_router

BASE_DIR = Path(__file__).resolve().parent.parent


def create_app(db_path: str | None = None, seed_demo: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app_instance: FastAPI):
        engine = CParkingEngineBridge(BASE_DIR / "c_engine")
        db = ParkingDatabase(db_path=db_path)
        db.bootstrap_and_sync_engine(engine, seed_demo=seed_demo)
        app_instance.state.engine = engine
        app_instance.state.db = db
        yield

    application = FastAPI(
        title="Smart Parking Management System (C Core + FastAPI)",
        description="College C Programming Capstone Project with compiled C shared library, SQLite persistence, and FastAPI.",
        version="1.0.0",
        lifespan=lifespan,
    )

    application.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
    templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
    application.include_router(api_router)

    def render_page(template_name: str, request: Request, active_page: str, page_title: str):
        return templates.TemplateResponse(
            request=request,
            name=template_name,
            context={
                "active_page": active_page,
                "page_title": page_title,
            },
        )

    @application.get("/", response_class=HTMLResponse)
    async def home_page(request: Request):
        return render_page("index.html", request, "home", "Smart Parking Management System")

    @application.get("/dashboard", response_class=HTMLResponse)
    async def dashboard_page(request: Request):
        return render_page("dashboard.html", request, "dashboard", "Live Parking Dashboard")

    @application.get("/parking-slots", response_class=HTMLResponse)
    async def parking_slots_page(request: Request):
        return render_page("parking_slots.html", request, "slots", "Parking Slot Visualization")

    @application.get("/vehicle-entry", response_class=HTMLResponse)
    async def vehicle_entry_page(request: Request):
        return render_page("vehicle_entry.html", request, "entry", "Vehicle Entry")

    @application.get("/vehicle-exit", response_class=HTMLResponse)
    async def vehicle_exit_page(request: Request):
        return render_page("vehicle_exit.html", request, "exit", "Vehicle Exit & Fee Calculator")

    @application.get("/vehicle-management", response_class=HTMLResponse)
    async def vehicle_management_page(request: Request):
        return render_page("vehicle_management.html", request, "vehicles", "Vehicle Management")

    @application.get("/parking-history", response_class=HTMLResponse)
    async def parking_history_page(request: Request):
        return render_page("parking_history.html", request, "history", "Parking History")

    @application.get("/admin", response_class=HTMLResponse)
    async def admin_page(request: Request):
        return render_page("admin.html", request, "admin", "Admin Dashboard")

    return application


app = create_app()

if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("app.main:app", host="0.0.0.0", port=port, reload=False)
