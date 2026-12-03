"""Donation module: validation + every DB operation on donations/claims/collections."""
from datetime import datetime

CATEGORIES = ["Cooked Meals", "Bakery", "Fruits & Vegetables", "Dairy", "Packaged Food", "Beverages", "Other"]
STATUSES = ["available", "claimed", "collected", "expired", "cancelled"]
FMT = "%Y-%m-%dT%H:%M"


def now_s():
    return datetime.now().strftime(FMT)


def ts():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def parse_dt(v):
    try:
        return datetime.strptime(v, FMT)
    except (ValueError, TypeError):
        return None


def validate_donation(form):
    """Returns (clean_data, errors). Rejects bad quantities/dates and missing safety info."""
    d = {k: form.get(k, "").strip() for k in (
        "food_name", "category", "description", "servings", "prepared_at", "expires_at",
        "pickup_location", "pickup_from", "pickup_until", "handling_info")}
    e = []
    if not 2 <= len(d["food_name"]) <= 100:
        e.append("Food name must be 2-100 characters.")
    if d["category"] not in CATEGORIES:
        e.append("Choose a valid category.")
    if len(d["description"]) > 500:
        e.append("Description is too long (max 500).")
    try:
        servings = int(d["servings"])
        if not 1 <= servings <= 10000:
            raise ValueError
        d["servings"] = servings
    except ValueError:
        e.append("Servings must be a whole number between 1 and 10000.")
    now = datetime.now()
    exp, pf, pu = parse_dt(d["expires_at"]), parse_dt(d["pickup_from"]), parse_dt(d["pickup_until"])
    if not exp or exp <= now:
        e.append("Use-by date/time must be valid and in the future.")
    if not pf or not pu:
        e.append("Pickup window start and end are required.")
    elif pu <= pf:
        e.append("Pickup window end must be after its start.")
    elif pu <= now:
        e.append("Pickup window must end in the future.")
    elif exp and pu > exp:
        e.append("Pickup window cannot end after the use-by time.")
    if d["prepared_at"]:
        prep = parse_dt(d["prepared_at"])
        if not prep or prep > now or (exp and prep >= exp):
            e.append("Preparation time must be valid, not in the future and before use-by.")
    else:
        d["prepared_at"] = None
    if not 5 <= len(d["pickup_location"]) <= 250:
        e.append("Pickup location must be 5-250 characters.")
    if not 5 <= len(d["handling_info"]) <= 500:
        e.append("Food handling info (storage/allergens) is required (5-500 chars).")
    if form.get("confirm_safe") != "on":
        e.append("You must confirm the food was prepared and stored safely.")
    return d, e


FIELDS = ("food_name", "category", "description", "servings", "prepared_at", "expires_at",
          "pickup_location", "pickup_from", "pickup_until", "handling_info")


def expire_overdue(db):
    """Mark still-available donations past their use-by time as expired."""
    db.execute("UPDATE donations SET status='expired', updated_at=? WHERE status='available' AND expires_at<=?",
               (ts(), now_s()))
    db.commit()


def create_donation(db, restaurant_id, d):
    cur = db.execute(
        f"INSERT INTO donations (restaurant_id,{','.join(FIELDS)}) VALUES (?,{','.join('?' * len(FIELDS))})",
        (restaurant_id, *[d[f] for f in FIELDS]))
    db.commit()
    return cur.lastrowid


def update_donation(db, donation_id, restaurant_id, d):
    sets = ",".join(f"{f}=?" for f in FIELDS)
    cur = db.execute(
        f"UPDATE donations SET {sets}, updated_at=? WHERE id=? AND restaurant_id=? AND status='available'",
        (*[d[f] for f in FIELDS], ts(), donation_id, restaurant_id))
    db.commit()
    return cur.rowcount == 1


def cancel_donation(db, donation_id, restaurant_id):
    cur = db.execute("UPDATE donations SET status='cancelled', updated_at=? "
                     "WHERE id=? AND restaurant_id=? AND status='available'", (ts(), donation_id, restaurant_id))
    db.commit()
    return cur.rowcount == 1


def claim_donation(db, donation_id, ngo_id):
    """Atomic claim: the conditional UPDATE only succeeds for ONE NGO, only while available and unexpired."""
    cur = db.execute(
        "UPDATE donations SET status='claimed', claimed_by_ngo_id=?, updated_at=? "
        "WHERE id=? AND status='available' AND expires_at>?", (ngo_id, ts(), donation_id, now_s()))
    if cur.rowcount != 1:
        db.rollback()
        return False
    db.execute("INSERT INTO claims (donation_id, ngo_id, claimed_at) VALUES (?,?,?)", (donation_id, ngo_id, ts()))
    db.commit()
    return True


def collect_claim(db, claim_id, ngo_id, user_id, notes=""):
    row = db.execute("SELECT donation_id FROM claims WHERE id=? AND ngo_id=? AND status='claimed'",
                     (claim_id, ngo_id)).fetchone()
    if not row:
        return False
    db.execute("UPDATE claims SET status='collected' WHERE id=?", (claim_id,))
    db.execute("UPDATE donations SET status='collected', updated_at=? WHERE id=?", (ts(), row["donation_id"]))
    db.execute("INSERT INTO collection_records (claim_id, collected_at, notes, confirmed_by) VALUES (?,?,?,?)",
               (claim_id, ts(), notes[:300], user_id))
    db.commit()
    return True


def restaurant_counts(db, restaurant_id):
    counts = {s: 0 for s in STATUSES}
    for r in db.execute("SELECT status, COUNT(*) c FROM donations WHERE restaurant_id=? GROUP BY status",
                        (restaurant_id,)):
        counts[r["status"]] = r["c"]
    counts["total"] = sum(counts.values())
    return counts
