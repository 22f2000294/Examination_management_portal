
from flask import Blueprint, request, redirect, url_for, flash, render_template
from app.extensions import db
from flask_login import (
    login_user,
    logout_user,
    current_user,
    login_required
)
from werkzeug.security import check_password_hash, generate_password_hash

from app.models import User


auth_bp = Blueprint("auth", __name__)
@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("home"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "")

        if not name or not email or not password:
            flash("All fields are required.")
            return redirect(url_for("auth.register"))

        if role not in ["Student", "Examiner"]:
            flash("Invalid registration role.")
            return redirect(url_for("auth.register"))

        existing_user = User.query.filter_by(email=email).first()

        if existing_user:
            flash("An account with this email already exists.")
            return redirect(url_for("auth.register"))

        user = User(
            name=name,
            email=email,
            password_hash=generate_password_hash(password),
            role=role,
            is_approved=(role == "Student")
        )

        db.session.add(user)
        db.session.commit()

        if role == "Examiner":
            flash("Registration successful. Wait for Admin approval.")
        else:
            flash("Registration successful. Please log in.")

        return redirect(url_for("auth.login"))

    return render_template("register.html")



@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        if current_user.role == "Admin":
            return redirect(url_for("auth.admin_dashboard"))
        elif current_user.role == "Student":
            return redirect(url_for("auth.student_dashboard"))
        elif current_user.role == "Examiner":
            return redirect(url_for("auth.examiner_dashboard"))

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
            elif user.role == "Student":
                return redirect(url_for("auth.student_dashboard"))
            elif user.role == "Examiner":
                return redirect(url_for("auth.examiner_dashboard"))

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



@auth_bp.route("/student/dashboard")
@login_required
def student_dashboard():
    if current_user.role != "Student":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    return render_template("student_dashboard.html")


@auth_bp.route("/examiner/dashboard")
@login_required
def examiner_dashboard():
    if current_user.role != "Examiner":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    if not current_user.is_approved:
        logout_user()
        flash("Your examiner account is awaiting approval.")
        return redirect(url_for("auth.login"))

    return render_template("examiner_dashboard.html")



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


