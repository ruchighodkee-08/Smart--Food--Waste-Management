import sqlite3
from datetime import datetime, timedelta
import pytest
from app import create_app
from app.donations import FMT


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.db"), "WTF_CSRF_ENABLED": False,
                       "RATELIMIT_ENABLED": False, "SECRET_KEY": "test"})


def reg_data(role, email, name="Test Org", password="Password123"):
    return {"role": role, "email": email, "name": name, "phone": "9876543210", "city": "Pune",
            "address": "12 Main Street", "password": password, "confirm": password}


def future(h):
    return (datetime.now() + timedelta(hours=h)).strftime(FMT)


def donation_form(**kw):
    d = {"food_name": "Veg Biryani", "category": "Cooked Meals", "description": "Fresh", "servings": "20",
         "prepared_at": "", "expires_at": future(6), "pickup_location": "Shop 5, MG Road",
         "pickup_from": future(1), "pickup_until": future(4), "handling_info": "Keep covered, contains nuts",
         "confirm_safe": "on"}
    d.update(kw)
    return d


@pytest.fixture
def make_client(app):
    def _make(role, email):
        c = app.test_client()
        c.post("/register", data=reg_data(role, email))
        c.post("/login", data={"email": email, "password": "Password123"})
        return c
    return _make


@pytest.fixture
def r1(make_client): return make_client("restaurant", "r1@test.com")
@pytest.fixture
def r2(make_client): return make_client("restaurant", "r2@test.com")
@pytest.fixture
def n1(make_client): return make_client("ngo", "n1@test.com")
@pytest.fixture
def n2(make_client): return make_client("ngo", "n2@test.com")


@pytest.fixture
def db_query(app):
    def q(sql, params=()):
        con = sqlite3.connect(app.config["DATABASE"])
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        try:
            rows = con.execute(sql, params).fetchall()
            con.commit()
            return rows
        finally:
            con.close()
    return q
