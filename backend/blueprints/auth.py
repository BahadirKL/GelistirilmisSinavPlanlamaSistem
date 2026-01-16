from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, current_user
from ..models import User

auth_bp = Blueprint("auth", __name__, url_prefix="")

def _redirect_after_login(user: User):
    if user.role == "admin":
        return redirect(url_for("admin.dashboard"))
    if user.role == "dept":
        return redirect(url_for("dept.dashboard"))
    if user.role == "teacher":
        return redirect(url_for("teacher.dashboard"))
    if user.role == "student":
        return redirect(url_for("student.dashboard"))
    return redirect(url_for("schedule.view_schedule"))

@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return _redirect_after_login(current_user)

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password):
            flash("Email veya şifre hatalı.", "danger")
            return render_template("login.html")

        login_user(user)
        flash("Giriş başarılı.", "success")
        return _redirect_after_login(user)

    return render_template("login.html")

@auth_bp.route("/logout")
def logout():
    logout_user()
    flash("Çıkış yapıldı.", "info")
    return redirect(url_for("index"))
