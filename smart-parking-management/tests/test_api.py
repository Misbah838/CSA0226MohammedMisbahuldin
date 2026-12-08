import asyncio
import tempfile
from pathlib import Path

import httpx
import pytest

from app.main import create_app


class SyncASGIClient:
    """Lightweight synchronous wrapper around httpx.AsyncClient + ASGITransport with lifespan."""

    def __init__(self, app):
        self.app = app
        self.loop = asyncio.new_event_loop()
        self._lifespan_cm = None
        self._client = None

    def __enter__(self):
        async def _start():
            self._lifespan_cm = self.app.router.lifespan_context(self.app)
            await self._lifespan_cm.__aenter__()
            transport = httpx.ASGITransport(app=self.app)
            self._client = httpx.AsyncClient(transport=transport, base_url="http://testserver")

        self.loop.run_until_complete(_start())
        return self

    def __exit__(self, exc_type, exc, tb):
        async def _stop():
            if self._client is not None:
                await self._client.aclose()
            if self._lifespan_cm is not None:
                await self._lifespan_cm.__aexit__(exc_type, exc, tb)

        self.loop.run_until_complete(_stop())
        self.loop.close()

    def get(self, url: str):
        return self.loop.run_until_complete(self._client.get(url))

    def post(self, url: str, json=None):
        return self.loop.run_until_complete(self._client.post(url, json=json))


@pytest.fixture()
def client():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = str(Path(tmpdir) / "api_test.db")
        app = create_app(db_path=db_path, seed_demo=True)
        with SyncASGIClient(app) as c:
            yield c


def test_health_and_dashboard_endpoints(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert data["c_engine_loaded"] is True
    assert data["total_slots"] >= 30

    dash = client.get("/api/dashboard")
    assert dash.status_code == 200
    d = dash.json()
    assert "statistics" in d
    assert "fee_config" in d
    assert d["statistics"]["total_slots"] == 36


def test_pages_render_without_error(client):
    for route in [
        "/",
        "/dashboard",
        "/parking-slots",
        "/vehicle-entry",
        "/vehicle-exit",
        "/vehicle-management",
        "/parking-history",
        "/admin",
    ]:
        r = client.get(route)
        assert r.status_code == 200
        assert "SmartPark C" in r.text


def test_vehicle_entry_duplicate_exit_and_history_flow(client):
    # Enter a new vehicle
    entry_resp = client.post(
        "/api/vehicle-entry",
        json={
            "registration_number": "MH20NEW1234",
            "vehicle_type": "Car",
            "owner_name": "Test Driver",
            "category": "Standard",
        },
    )
    assert entry_resp.status_code == 200
    entry_data = entry_resp.json()
    allocated_slot = entry_data["slot"]["slot_no"]

    # Duplicate entry must fail with 409
    dup_resp = client.post(
        "/api/vehicle-entry",
        json={
            "registration_number": "MH20NEW1234",
            "vehicle_type": "Car",
        },
    )
    assert dup_resp.status_code == 409

    # Check vehicle management search
    veh_resp = client.get("/api/vehicles?search=MH20NEW1234&status=Parked")
    assert veh_resp.status_code == 200
    assert veh_resp.json()["count"] == 1

    # Exit with simulated 3 hours
    exit_resp = client.post(
        "/api/vehicle-exit",
        json={
            "registration_number": "MH20NEW1234",
            "simulated_hours": 3.0,
            "payment_method": "Simulated UPI",
        },
    )
    assert exit_resp.status_code == 200
    tx = exit_resp.json()["transaction"]
    assert tx["slot_no"] == allocated_slot
    assert tx["total_fee"] == 80.0  # 40 + 2*20

    # History contains the transaction
    hist_resp = client.get("/api/parking-history?search=MH20NEW1234")
    assert hist_resp.status_code == 200
    assert hist_resp.json()["count"] == 1


def test_reservation_fee_config_and_admin_endpoints(client):
    # Reserve slot 18
    r = client.post(
        "/api/reserve-slot",
        json={"slot_no": 18, "registration_number": "KA09RES001", "vehicle_type": "Car"},
    )
    assert r.status_code == 200
    assert r.json()["slot"]["status"] == "Reserved"

    # Cancel reservation
    c = client.post("/api/cancel-reservation", json={"slot_no": 18})
    assert c.status_code == 200
    assert c.json()["slot"]["status"] == "Available"

    # Admin login
    bad_login = client.post("/api/admin/login", json={"username": "admin", "password": "wrong"})
    assert bad_login.status_code == 401

    good_login = client.post("/api/admin/login", json={"username": "admin", "password": "smartpark2026"})
    assert good_login.status_code == 200
    assert good_login.json()["authenticated"] is True

    # Update capacity
    cap = client.post("/api/admin/capacity", json={"capacity": 42})
    assert cap.status_code == 200
    assert cap.json()["statistics"]["total_slots"] == 42

    # Fee calculator endpoint
    calc = client.post("/api/calculate-fee", json={"vehicle_type": "Electric Vehicle", "duration_hours": 2.5})
    assert calc.status_code == 200
    assert calc.json()["breakdown"]["total_fee"] == 60.0  # 30 + 2*15
