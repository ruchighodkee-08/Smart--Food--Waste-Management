from flask import Blueprint, current_app, render_template
from .db import get_db
from .donations import expire_overdue, now_s

bp = Blueprint("main", __name__)


@bp.route("/")
def index():
    db = get_db()
    expire_overdue(db)
    stats = db.execute(
        "SELECT (SELECT COUNT(*) FROM donations) donations,"
        " (SELECT COALESCE(SUM(servings),0) FROM donations WHERE status IN ('claimed','collected')) servings,"
        " (SELECT COUNT(*) FROM restaurants) restaurants, (SELECT COUNT(*) FROM ngos) ngos").fetchone()
    latest = db.execute(
        "SELECT d.*, r.name rname, r.city rcity FROM donations d JOIN restaurants r ON r.id=d.restaurant_id "
        "WHERE d.status='available' AND d.expires_at>? ORDER BY d.created_at DESC LIMIT 3", (now_s(),)).fetchall()
    return render_template("index.html", stats=stats, latest=latest)


@bp.route("/about")
def about():
    return render_template("about.html")


@bp.route("/contact")
def contact():
    return render_template("contact.html", email=current_app.config["CONTACT_EMAIL"])


@bp.route("/how-it-works")
def how_it_works():
    return render_template("how_it_works.html")


@bp.route("/faq")
def faq():
    return render_template("faq.html")


@bp.route("/food-safety")
def food_safety():
    return render_template("food_safety.html")


@bp.route("/privacy")
def privacy():
    return render_template("privacy.html")
