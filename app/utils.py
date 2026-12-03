import re
from functools import wraps
from flask import abort, current_app
from flask_login import current_user

PHONE_RE = re.compile(r"[0-9+\-\s()]{7,15}")
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def role_required(role):
    """Allow only logged-in users with the given role (401->login, wrong role->403)."""
    def deco(f):
        @wraps(f)
        def wrapper(*a, **k):
            if not current_user.is_authenticated:
                return current_app.login_manager.unauthorized()
            if current_user.role != role:
                abort(403)
            return f(*a, **k)
        return wrapper
    return deco


def validate_profile(form, role):
    """Validate shared profile fields. Returns (clean_dict, errors)."""
    d = {k: form.get(k, "").strip() for k in ("name", "phone", "address", "city", "registration_no")}
    e = []
    if not 2 <= len(d["name"]) <= 100:
        e.append("Name must be 2-100 characters.")
    if not PHONE_RE.fullmatch(d["phone"]):
        e.append("Enter a valid phone number (7-15 digits).")
    if not 5 <= len(d["address"]) <= 250:
        e.append("Address must be 5-250 characters.")
    if not 2 <= len(d["city"]) <= 80:
        e.append("City must be 2-80 characters.")
    if len(d["registration_no"]) > 50:
        e.append("Registration number is too long.")
    return d, e
