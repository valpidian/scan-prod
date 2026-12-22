from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from app.extensions import db, limiter
from app.models.user import User
from app.utils.auth import current_user, login_user, logout_user, safe_redirect_target
from app.utils.logging_helpers import audit

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def login():
    if current_user():
        return redirect(url_for("dashboard.index"))
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        user = User.query.filter_by(username=username, is_active=True).first()
        if not user or not user.check_password(password):
            audit("Authentication failed | username_supplied=%s", bool(username))
            flash("Invalid credentials.", "danger")
            return redirect(url_for("auth.login"))
        if user.needs_password_rehash:
            user.set_password(password)
            db.session.commit()
        audit("Authentication succeeded | user_id=%s", user.id)
        session.clear()
        login_user(user)
        return redirect(safe_redirect_target(request.args.get("next")))
    return render_template("auth/login.html")


@bp.route("/logout", methods=["POST"])
def logout():
    user = current_user()
    if user:
        audit("Authentication ended | user_id=%s", user.id)
    logout_user()
    session.clear()
    return redirect(url_for("auth.login"))
