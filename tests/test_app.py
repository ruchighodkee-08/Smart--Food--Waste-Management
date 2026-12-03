import sqlite3
import pytest
from conftest import donation_form, future, reg_data


def new_donation(client, db_query, **kw):
    client.post("/restaurant/donations/new", data=donation_form(**kw))
    return db_query("SELECT id FROM donations ORDER BY id DESC")[0]["id"]


# ---- auth ----
def test_registration(app, db_query):
    r = app.test_client().post("/register", data=reg_data("restaurant", "a@b.com"))
    assert r.status_code == 302
    assert db_query("SELECT role FROM users WHERE email='a@b.com'")[0]["role"] == "restaurant"
    assert len(db_query("SELECT * FROM restaurants")) == 1
    assert db_query("SELECT password_hash FROM users")[0][0] != "Password123"


def test_duplicate_email(app):
    c = app.test_client()
    c.post("/register", data=reg_data("ngo", "dup@b.com"))
    r = c.post("/register", data=reg_data("restaurant", "DUP@b.com"))
    assert r.status_code == 400 and b"already exists" in r.data


def test_weak_password_rejected(app):
    r = app.test_client().post("/register", data=reg_data("ngo", "w@b.com", password="short"))
    assert r.status_code == 400


def test_login_logout(app, make_client):
    c = make_client("ngo", "n@b.com")
    assert c.get("/ngo/dashboard").status_code == 200
    c.post("/logout")
    assert c.get("/ngo/dashboard").status_code == 302


def test_invalid_login(app, make_client):
    make_client("ngo", "n@b.com")
    r = app.test_client().post("/login", data={"email": "n@b.com", "password": "wrong"})
    assert r.status_code == 401 and b"Invalid email or password" in r.data


def test_role_based_access(r1, n1, app):
    assert r1.get("/ngo/dashboard").status_code == 403
    assert n1.get("/restaurant/dashboard").status_code == 403
    assert app.test_client().get("/restaurant/dashboard").status_code == 302


def test_public_pages(app):
    c = app.test_client()
    for u in ("/", "/about", "/contact", "/login", "/register"):
        assert c.get(u).status_code == 200
    assert c.get("/nope").status_code == 404


# ---- donations ----
def test_create_and_pages(r1, db_query):
    did = new_donation(r1, db_query)
    assert db_query("SELECT status FROM donations WHERE id=?", (did,))[0]["status"] == "available"
    for u in ("/restaurant/dashboard", "/restaurant/donations", "/restaurant/donations/new",
              f"/restaurant/donations/{did}/edit", "/restaurant/profile"):
        assert r1.get(u).status_code == 200


def test_edit_donation(r1, db_query):
    did = new_donation(r1, db_query)
    r = r1.post(f"/restaurant/donations/{did}/edit", data=donation_form(servings="55"))
    assert r.status_code == 302
    assert db_query("SELECT servings FROM donations WHERE id=?", (did,))[0][0] == 55


@pytest.mark.parametrize("bad", [{"servings": "0"}, {"servings": "abc"}, {"expires_at": "2000-01-01T10:00"},
                                 {"pickup_until": future(0)}, {"confirm_safe": ""}, {"category": "Weapons"},
                                 {"handling_info": ""}, {"pickup_until": future(9)}])
def test_invalid_donation_rejected(r1, db_query, bad):
    r = r1.post("/restaurant/donations/new", data=donation_form(**bad))
    assert r.status_code == 400
    assert db_query("SELECT * FROM donations") == []


def test_cancel_donation(r1, db_query):
    did = new_donation(r1, db_query)
    r1.post(f"/restaurant/donations/{did}/cancel")
    assert db_query("SELECT status FROM donations")[0][0] == "cancelled"


# ---- ngo flow ----
def test_browse_search_filter(r1, n1, db_query):
    new_donation(r1, db_query)
    assert b"Veg Biryani" in n1.get("/ngo/food").data
    assert b"Veg Biryani" in n1.get("/ngo/food?q=biry&category=Cooked+Meals&expiry=24").data
    assert b"Veg Biryani" not in n1.get("/ngo/food?q=pizza").data
    assert b"Veg Biryani" not in n1.get("/ngo/food?category=Bakery").data


def test_claim_success_and_address_privacy(r1, n1, n2, db_query):
    did = new_donation(r1, db_query)
    assert b"Shop 5, MG Road" not in n1.get(f"/ngo/food/{did}").data
    assert b"Shop 5, MG Road" not in n1.get("/").data
    assert n1.post(f"/ngo/food/{did}/claim").status_code == 302
    assert db_query("SELECT status FROM donations")[0][0] == "claimed"
    assert b"Shop 5, MG Road" in n1.get("/ngo/claims").data
    assert b"Veg Biryani" not in n2.get("/ngo/food").data      # claimed items leave the feed
    assert n2.get(f"/ngo/food/{did}").status_code == 404


def test_duplicate_claim_prevented(r1, n1, n2, db_query):
    did = new_donation(r1, db_query)
    n1.post(f"/ngo/food/{did}/claim")
    r = n2.post(f"/ngo/food/{did}/claim", follow_redirects=True)
    assert b"no longer available" in r.data
    assert len(db_query("SELECT * FROM claims")) == 1


def test_expired_cannot_be_claimed(r1, n1, db_query):
    did = new_donation(r1, db_query)
    db_query("UPDATE donations SET expires_at='2000-01-01T00:00', pickup_from='1999-01-01T00:00', "
             "pickup_until='1999-01-02T00:00' WHERE id=?", (did,))
    n1.post(f"/ngo/food/{did}/claim")
    assert db_query("SELECT * FROM claims") == []
    n1.get("/ngo/food")
    assert db_query("SELECT status FROM donations")[0][0] == "expired"


def test_collection_confirmation(r1, n1, db_query):
    did = new_donation(r1, db_query)
    n1.post(f"/ngo/food/{did}/claim")
    cid = db_query("SELECT id FROM claims")[0][0]
    assert n1.post(f"/ngo/claims/{cid}/collect", data={"notes": "all good"}).status_code == 302
    assert db_query("SELECT status FROM donations")[0][0] == "collected"
    assert db_query("SELECT notes FROM collection_records")[0][0] == "all good"
    assert b"Veg Biryani" in n1.get("/ngo/history").data
    assert n1.post(f"/ngo/claims/{cid}/collect").status_code == 404   # cannot collect twice


# ---- authorization ----
def test_unauthorized_record_access(r1, r2, n1, n2, db_query):
    did = new_donation(r1, db_query)
    assert r2.get(f"/restaurant/donations/{did}/edit").status_code == 404
    assert r2.post(f"/restaurant/donations/{did}/edit", data=donation_form()).status_code == 404
    assert r2.post(f"/restaurant/donations/{did}/cancel").status_code == 404
    assert db_query("SELECT status FROM donations")[0][0] == "available"
    n1.post(f"/ngo/food/{did}/claim")
    cid = db_query("SELECT id FROM claims")[0][0]
    assert n2.post(f"/ngo/claims/{cid}/collect").status_code == 404
    assert db_query("SELECT status FROM claims")[0][0] == "claimed"


# ---- database integrity ----
def test_database_integrity(app, r1, db_query):
    with pytest.raises(sqlite3.IntegrityError):
        db_query("INSERT INTO donations (restaurant_id,food_name,category,servings,expires_at,pickup_location,"
                 "pickup_from,pickup_until,handling_info) VALUES (999,'x','Other',5,'2030-01-01T00:00','loc',"
                 "'2030-01-01T00:00','2030-01-01T01:00','h')")
    with pytest.raises(sqlite3.IntegrityError):
        db_query("INSERT INTO donations (restaurant_id,food_name,category,servings,expires_at,pickup_location,"
                 "pickup_from,pickup_until,handling_info) VALUES (1,'x','Other',0,'2030-01-01T00:00','loc',"
                 "'2030-01-01T00:00','2030-01-01T01:00','h')")


def test_info_pages(app):
    c = app.test_client()
    for u in ("/how-it-works", "/faq", "/food-safety", "/privacy", "/about", "/contact"):
        assert c.get(u).status_code == 200


def test_change_password(app, make_client):
    c = make_client("ngo", "pw@test.com")
    assert c.get("/account/password").status_code == 200
    bad = c.post("/account/password", data={"current": "wrong", "new": "NewPass123", "confirm": "NewPass123"})
    assert bad.status_code == 400
    ok = c.post("/account/password", data={"current": "Password123", "new": "NewPass123", "confirm": "NewPass123"})
    assert ok.status_code == 302
    c.post("/logout")
    assert c.post("/login", data={"email": "pw@test.com", "password": "NewPass123"}).status_code == 302
