from datetime import datetime, timedelta
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from .db import get_db
from .donations import FMT, CATEGORIES, claim_donation, collect_claim, expire_overdue, now_s
from .utils import role_required, validate_profile

bp = Blueprint("ngo", __name__, url_prefix="/ngo")

CLAIM_SQL = ("SELECT c.id claim_id, c.status claim_status, c.claimed_at, d.*, r.name rname, r.phone rphone, "
             "r.city rcity, cr.collected_at, cr.notes FROM claims c JOIN donations d ON d.id=c.donation_id "
             "JOIN restaurants r ON r.id=d.restaurant_id LEFT JOIN collection_records cr ON cr.claim_id=c.id "
             "WHERE c.ngo_id=?")


@bp.route("/dashboard")
@role_required("ngo")
def dashboard():
    db = get_db()
    expire_overdue(db)
    nid = current_user.profile_id
    stats = db.execute(
        "SELECT (SELECT COUNT(*) FROM donations WHERE status='available' AND expires_at>?) available,"
        " (SELECT COUNT(*) FROM claims WHERE ngo_id=?) claimed,"
        " (SELECT COUNT(*) FROM claims WHERE ngo_id=? AND status='claimed') pending,"
        " (SELECT COUNT(*) FROM claims WHERE ngo_id=? AND status='collected') completed",
        (now_s(), nid, nid, nid)).fetchone()
    recent = db.execute(CLAIM_SQL + " ORDER BY c.claimed_at DESC, c.id DESC LIMIT 5", (nid,)).fetchall()
    soon = db.execute("SELECT d.*, r.name rname, r.city rcity FROM donations d JOIN restaurants r ON r.id=d.restaurant_id "
                      "WHERE d.status='available' AND d.expires_at>? ORDER BY d.expires_at LIMIT 3", (now_s(),)).fetchall()
    meals = db.execute("SELECT COALESCE(SUM(d.servings),0) FROM claims c JOIN donations d ON d.id=c.donation_id "
                       "WHERE c.ngo_id=? AND c.status='collected'", (nid,)).fetchone()[0]
    return render_template("ngo/dashboard.html", stats=stats, recent=recent, categories=CATEGORIES, soon=soon, meals=meals)


@bp.route("/profile", methods=["GET", "POST"])
@role_required("ngo")
def profile():
    db = get_db()
    if request.method == "POST":
        d, errors = validate_profile(request.form, "ngo")
        if errors:
            for m in errors:
                flash(m, "danger")
        else:
            db.execute("UPDATE ngos SET name=?,phone=?,address=?,city=?,registration_no=?,"
                       "updated_at=datetime('now') WHERE id=?",
                       (d["name"], d["phone"], d["address"], d["city"], d["registration_no"], current_user.profile_id))
            db.commit()
            flash("Profile updated.", "success")
            return redirect(url_for("ngo.profile"))
    row = db.execute("SELECT * FROM ngos WHERE id=?", (current_user.profile_id,)).fetchone()
    return render_template("ngo/profile.html", p=dict(request.form) if request.method == "POST" else dict(row))


@bp.route("/food")
@role_required("ngo")
def available_food():
    db = get_db()
    expire_overdue(db)
    q, cat, exp = request.args.get("q", "").strip(), request.args.get("category", ""), request.args.get("expiry", "")
    sql = ("SELECT d.*, r.name rname, r.city rcity FROM donations d JOIN restaurants r ON r.id=d.restaurant_id "
           "WHERE d.status='available' AND d.expires_at>?")
    params = [now_s()]
    if q:
        sql += " AND d.food_name LIKE ?"
        params.append(f"%{q}%")
    if cat in CATEGORIES:
        sql += " AND d.category=?"
        params.append(cat)
    if exp in ("6", "24", "48"):
        sql += " AND d.expires_at<=?"
        params.append((datetime.now() + timedelta(hours=int(exp))).strftime(FMT))
    rows = db.execute(sql + " ORDER BY d.expires_at ASC", params).fetchall()
    return render_template("ngo/available_food.html", rows=rows, q=q, cat=cat, exp=exp, categories=CATEGORIES)


@bp.route("/food/<int:donation_id>")
@role_required("ngo")
def donation_details(donation_id):
    db = get_db()
    expire_overdue(db)
    d = db.execute("SELECT d.*, r.name rname, r.city rcity, r.phone rphone FROM donations d "
                   "JOIN restaurants r ON r.id=d.restaurant_id WHERE d.id=?", (donation_id,)).fetchone()
    mine = d and d["claimed_by_ngo_id"] == current_user.profile_id
    if not d or not (d["status"] == "available" or mine):
        abort(404)
    return render_template("ngo/donation_details.html", d=d, mine=mine)


@bp.route("/food/<int:donation_id>/claim", methods=["POST"])
@role_required("ngo")
def claim(donation_id):
    if claim_donation(get_db(), donation_id, current_user.profile_id):
        flash("Donation claimed! Pickup details are now visible in My Claims.", "success")
        return redirect(url_for("ngo.my_claims"))
    flash("Sorry, this donation is no longer available.", "warning")
    return redirect(url_for("ngo.available_food"))


@bp.route("/claims")
@role_required("ngo")
def my_claims():
    rows = get_db().execute(CLAIM_SQL + " AND c.status='claimed' ORDER BY d.pickup_from",
                            (current_user.profile_id,)).fetchall()
    return render_template("ngo/my_claims.html", rows=rows)


@bp.route("/claims/<int:claim_id>/collect", methods=["POST"])
@role_required("ngo")
def collect(claim_id):
    ok = collect_claim(get_db(), claim_id, current_user.profile_id, current_user.id, request.form.get("notes", ""))
    if not ok:
        abort(404)
    flash("Collection confirmed. Thank you!", "success")
    return redirect(url_for("ngo.collection_history"))


@bp.route("/history")
@role_required("ngo")
def collection_history():
    rows = get_db().execute(CLAIM_SQL + " AND c.status='collected' ORDER BY cr.collected_at DESC",
                            (current_user.profile_id,)).fetchall()
    return render_template("ngo/collection_history.html", rows=rows)
