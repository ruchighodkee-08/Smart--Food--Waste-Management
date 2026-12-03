from flask import Flask, render_template
from config import get_config
from .extensions import csrf, login_manager
from . import db as database


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.from_object(get_config())
    if overrides:
        app.config.update(overrides)

    database.migrate(app.config["DATABASE"])
    database.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)

    from .auth import bp as auth_bp
    from .main import bp as main_bp
    from .restaurant import bp as restaurant_bp
    from .ngo import bp as ngo_bp
    for bp in (main_bp, auth_bp, restaurant_bp, ngo_bp):
        app.register_blueprint(bp)

    app.add_template_filter(lambda s: s.replace("T", " ") if s else "—", "dt")

    for code, tpl in ((403, "403.html"), (404, "404.html"), (500, "500.html")):
        app.register_error_handler(code, lambda e, t=tpl, c=code: (render_template(t), c))
    return app
