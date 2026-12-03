from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from .db import get_db
from .donations import (CATEGORIES, STATUSES, cancel_donation, create_donation, expire_overdue,
                        restaurant_counts, update_donation, validate_donation)
from .utils import role_required, validate_profile

bp = Blueprint("restaurant", __name__, url_prefix="/restaurant")


def _own(db, donation_id):
    """Fetch a donation only if it belongs to the current restaurant (404 otherwise)."""
    row = db.execute("SELECT * FROM donations WHERE id=? AND restaurant_id=?",
                     (donation_id, current_user.profile_id)).fetchone()
    if not row:
        abort(404)
    return row


@bp.route("/dashboard")
@role_required("restaurant")
def dashboard():
    db = get_db()
    expire_overdue(db)
    recent = db.execute("SELECT * FROM donations WHERE restaurant_id=? ORDER BY updated_at DESC, id DESC LIMIT 5",
                        (current_user.profile_id,)).fetchall()
    rescued = db.execute("SELECT COALESCE(SUM(servings),0) FROM donations WHERE restaurant_id=? AND status='collected'",
                         (current_user.profile_id,)).fetchone()[0]
    return render_template("restaurant/dashboard.html", counts=restaurant_counts(db, current_user.profile_id),
                           recent=recent, rescued=rescued)


@bp.route("/profile", methods=["GET", "POST"])
@role_required("restaurant")
def profile():
    db = get_db()
    if request.method == "POST":
        d, errors = validate_profile(request.form, "restaurant")
        if errors:
            for m in errors:
                flash(m, "danger")
        else:
            db.execute("UPDATE restaurants SET name=?,phone=?,address=?,city=?,updated_at=datetime('now') WHERE id=?",
                       (d["name"], d["phone"], d["address"], d["city"], current_user.profile_id))
            db.commit()
            flash("Profile updated.", "success")
            return redirect(url_for("restaurant.profile"))
    row = db.execute("SELECT * FROM restaurants WHERE id=?", (current_user.profile_id,)).fetchone()
    return render_template("restaurant/profile.html", p=dict(request.form) if request.method == "POST" else dict(row))


@bp.route("/donations")
@role_required("restaurant")
def my_donations():
    db = get_db()
    expire_overdue(db)
    status = request.args.get("status", "")
    sql = ("SELECT d.*, n.name ngo_name, n.phone ngo_phone FROM donations d "
           "LEFT JOIN ngos n ON n.id=d.claimed_by_ngo_id WHERE d.restaurant_id=?")
    params = [current_user.profile_id]
    if status in STATUSES:
        sql += " AND d.status=?"
        params.append(status)
    rows = db.execute(sql + " ORDER BY d.created_at DESC", params).fetchall()
    return render_template("restaurant/my_donations.html", rows=rows, status=status, statuses=STATUSES)


@bp.route("/donations/new", methods=["GET", "POST"])
@role_required("restaurant")
def add_donation():
    if request.method == "POST":
        d, errors = validate_donation(request.form)
        if errors:
            for m in errors:
                flash(m, "danger")
            return render_template("restaurant/add_donation.html", v=request.form, categories=CATEGORIES), 400
        create_donation(get_db(), current_user.profile_id, d)
        flash("Donation listed successfully.", "success")
        return redirect(url_for("restaurant.my_donations"))
    return render_template("restaurant/add_donation.html", v={}, categories=CATEGORIES)


@bp.route("/donations/<int:donation_id>/edit", methods=["GET", "POST"])
@role_required("restaurant")
def edit_donation(donation_id):
    db = get_db()
    row = _own(db, donation_id)
    if row["status"] != "available":
        flash("Only available donations can be edited.", "warning")
        return redirect(url_for("restaurant.my_donations"))
    if request.method == "POST":
        d, errors = validate_donation(request.form)
        if errors:
            for m in errors:
                flash(m, "danger")
            return render_template("restaurant/edit_donation.html", v=request.form, d=row, categories=CATEGORIES), 400
        if update_donation(db, donation_id, current_user.profile_id, d):
            flash("Donation updated.", "success")
        else:
            flash("This donation can no longer be edited.", "warning")
        return redirect(url_for("restaurant.my_donations"))
    return render_template("restaurant/edit_donation.html", v={**dict(row), "confirm_safe": "on"}, d=row,
                           categories=CATEGORIES)


@bp.route("/donations/<int:donation_id>/cancel", methods=["POST"])
@role_required("restaurant")
def cancel(donation_id):
    db = get_db()
    _own(db, donation_id)
    flash("Donation cancelled." if cancel_donation(db, donation_id, current_user.profile_id)
          else "Only available donations can be cancelled.", "info")
    return redirect(url_for("restaurant.my_donations"))
