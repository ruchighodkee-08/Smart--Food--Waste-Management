import sqlite3
import time
from collections import defaultdict
from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import UserMixin, current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash
from .db import get_db
from .extensions import login_manager
from .utils import EMAIL_RE, validate_profile

bp = Blueprint("auth", __name__)
_attempts = defaultdict(list)


def rate_limited(limit=10, window=60):
    """Simple in-memory per-IP limiter (fine for a single-instance SQLite deployment)."""
    if not current_app.config.get("RATELIMIT_ENABLED", True):
        return False
    now, ip = time.time(), request.remote_addr
    _attempts[ip] = [t for t in _attempts[ip] if now - t < window] + [now]
    return len(_attempts[ip]) > limit


class User(UserMixin):
    def __init__(self, row):
        self.id, self.email, self.role = row["id"], row["email"], row["role"]
        self.profile_id, self.name = row["profile_id"], row["name"]


@login_manager.user_loader
def load_user(user_id):
    row = get_db().execute(
        "SELECT u.id,u.email,u.role,COALESCE(r.id,n.id) profile_id,COALESCE(r.name,n.name) name "
        "FROM users u LEFT JOIN restaurants r ON r.user_id=u.id LEFT JOIN ngos n ON n.user_id=u.id "
        "WHERE u.id=?", (user_id,)).fetchone()
    return User(row) if row else None


def _home():
    return redirect(url_for(f"{current_user.role}.dashboard"))


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return _home()
    if request.method == "POST":
        if rate_limited():
            flash("Too many attempts. Please wait a minute.", "danger")
            return render_template("register.html", v=request.form), 429
        f = request.form
        role = f.get("role", "")
        email, pw = f.get("email", "").strip().lower(), f.get("password", "")
        data, errors = validate_profile(f, role)
        if role not in ("restaurant", "ngo"):
            errors.append("Select a valid account type.")
        if not EMAIL_RE.fullmatch(email) or len(email) > 120:
            errors.append("Enter a valid email address.")
        if len(pw) < 8 or pw.isdigit() or pw.isalpha():
            errors.append("Password needs 8+ characters with letters and numbers.")
        if pw != f.get("confirm", ""):
            errors.append("Passwords do not match.")
        if not errors:
            db = get_db()
            try:
                cur = db.execute("INSERT INTO users (email,password_hash,role) VALUES (?,?,?)",
                                 (email, generate_password_hash(pw), role))
                uid = cur.lastrowid
                if role == "restaurant":
                    db.execute("INSERT INTO restaurants (user_id,name,phone,address,city) VALUES (?,?,?,?,?)",
                               (uid, data["name"], data["phone"], data["address"], data["city"]))
                else:
                    db.execute("INSERT INTO ngos (user_id,name,phone,address,city,registration_no) "
                               "VALUES (?,?,?,?,?,?)", (uid, data["name"], data["phone"], data["address"],
                                                        data["city"], data["registration_no"]))
                db.commit()
                flash("Account created. Please log in.", "success")
                return redirect(url_for("auth.login"))
            except sqlite3.IntegrityError:
                db.rollback()
                errors.append("An account with this email already exists.")
        for m in errors:
            flash(m, "danger")
        return render_template("register.html", v=request.form), 400
    return render_template("register.html", v={})


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return _home()
    if request.method == "POST":
        if rate_limited():
            flash("Too many attempts. Please wait a minute.", "danger")
            return render_template("login.html"), 429
        email, pw = request.form.get("email", "").strip().lower(), request.form.get("password", "")
        row = get_db().execute("SELECT id, password_hash FROM users WHERE email=?", (email,)).fetchone()
        if row and check_password_hash(row["password_hash"], pw):
            login_user(load_user(row["id"]))
            return _home()
        flash("Invalid email or password.", "danger")
        return render_template("login.html"), 401
    return render_template("login.html")


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.index"))


@bp.route("/account/password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        if rate_limited():
            flash("Too many attempts. Please wait a minute.", "danger")
            return render_template("account_password.html"), 429
        db = get_db()
        row = db.execute("SELECT password_hash FROM users WHERE id=?", (current_user.id,)).fetchone()
        cur, new, conf = (request.form.get(k, "") for k in ("current", "new", "confirm"))
        errors = []
        if not check_password_hash(row["password_hash"], cur):
            errors.append("Current password is incorrect.")
        if len(new) < 8 or new.isdigit() or new.isalpha():
            errors.append("New password needs 8+ characters with letters and numbers.")
        if new != conf:
            errors.append("New passwords do not match.")
        if errors:
            for m in errors:
                flash(m, "danger")
            return render_template("account_password.html"), 400
        db.execute("UPDATE users SET password_hash=?, updated_at=datetime('now') WHERE id=?",
                   (generate_password_hash(new), current_user.id))
        db.commit()
        flash("Password updated successfully.", "success")
        return _home()
    return render_template("account_password.html")
