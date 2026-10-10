
from flask import Blueprint, request, redirect, url_for, flash, render_template
from app.extensions import db
from flask_login import (
    login_user,
    logout_user,
    current_user,
    login_required
)
from werkzeug.security import check_password_hash

from app.models import User


auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        if current_user.role == "Admin":
            return redirect(url_for("auth.admin_dashboard"))
        return redirect(url_for("home"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password_hash, password):

            if user.role == "Examiner" and not user.is_approved:
                flash("Your examiner account is awaiting approval.")
                return redirect(url_for("auth.login"))

            login_user(user)
            flash("Login successful!")

            if user.role == "Admin":
                return redirect(url_for("auth.admin_dashboard"))

            return redirect(url_for("home"))

        flash("Invalid email or password.")
        return redirect(url_for("auth.login"))

    return render_template("login.html")


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.")
    return redirect(url_for("home"))


@auth_bp.route("/admin/dashboard")
@login_required
def admin_dashboard():
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    return render_template("admin_dashboard.html")



@auth_bp.route("/admin/examiners")
@login_required
def manage_examiners():
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    pending_examiners = User.query.filter_by(
        role="Examiner",
        is_approved=False
    ).all()

    return render_template(
        "examiner_approvals.html",
        examiners=pending_examiners
    )


@auth_bp.route("/admin/approve-examiner/<int:user_id>", methods=["POST"])
@login_required
def approve_examiner(user_id):
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    examiner = User.query.filter_by(
        id=user_id,
        role="Examiner"
    ).first_or_404()

    examiner.is_approved = True
    db.session.commit()

    flash("Examiner approved successfully!")
    return redirect(url_for("auth.manage_examiners"))


@auth_bp.route("/admin/users")
@login_required
def manage_users():
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    users = User.query.order_by(User.id.asc()).all()

    return render_template("manage_users.html", users=users)


