from flask import current_app
from flask import abort
from datetime import datetime
import math
from sqlalchemy.exc import SQLAlchemyError
from flask import (
    Blueprint,
    request,
    redirect,
    url_for,
    flash,
    render_template,
    jsonify
)

from app.models import (
    User,
    Examination,
    ExaminationSlot,
    Booking,
    Course
)

from app.extensions import db
from flask_login import (
    login_user,
    logout_user,
    current_user,
    login_required
)
from werkzeug.security import check_password_hash, generate_password_hash

from app.models import User, Examination, ExaminationSlot, Booking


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

        # 1. Check required fields
        if not name or not email or not password:
            flash("All fields are required.")
            return redirect(url_for("auth.register"))

        # 2. Validate name
        if len(name) < 2 or not any(char.isalpha() for char in name):
            flash("Name must contain at least 2 characters and a letter.")
            return redirect(url_for("auth.register"))

        # 3. Validate email format
        if (
            "@" not in email
            or email.startswith("@")
            or email.endswith("@")
            or "." not in email.split("@")[-1]
            or " " in email
        ):
            flash("Please enter a valid email address.")
            return redirect(url_for("auth.register"))

        # 4. Validate password length
        if len(password) < 8:
            flash("Password must be at least 8 characters long.")
            return redirect(url_for("auth.register"))

        # 5. Validate registration role
        if role not in ["Student", "Examiner"]:
            flash("Invalid registration role.")
            return redirect(url_for("auth.register"))

        # 6. Check whether email already exists
        existing_user = User.query.filter_by(email=email).first()

        if existing_user:
            flash("An account with this email already exists.")
            return redirect(url_for("auth.register"))

        # 7. Create user account
        user = User(
            name=name,
            email=email,
            role=role,
            is_approved=(role == "Student")
        )

        # Hash the password
        user.set_password(password)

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

        # Check account status
        if user and not user.is_active:
            flash("Your account has been deactivated. Please contact the Admin.")
            return redirect(url_for("auth.login"))

        # Verify password using User model method
        if user and user.check_password(password):

            # Check Examiner approval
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



@auth_bp.route("/")
def home():
    return redirect(url_for("auth.login"))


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
        abort(403)

    from app.models import (
        Course,
        Examination,
        ExaminationSlot,
        Booking
    )
    from sqlalchemy import func

    total_courses = Course.query.count()
    total_examinations = Examination.query.count()
    total_examiners = User.query.filter_by(role="Examiner").count()
    total_students = User.query.filter_by(role="Student").count()
    total_slots = ExaminationSlot.query.count()
    total_bookings = Booking.query.count()

    # Booking status statistics
    booked_count = Booking.query.filter_by(
        status="Booked"
    ).count()

    completed_count = Booking.query.filter_by(
        status="Completed"
    ).count()

    cancelled_count = Booking.query.filter_by(
        status="Cancelled"
    ).count()

    # Examination completion statistics
    examination_stats = {
        "total": total_examinations,
        "active": Examination.query.filter_by(
            is_active=True
        ).count(),
        "inactive": Examination.query.filter_by(
            is_active=False
        ).count()
    }

    # Examiner workload: number of bookings assigned
    examiner_workload = (
        db.session.query(
            User.name,
            func.count(Booking.id).label("booking_count")
        )
        .join(
            ExaminationSlot,
            ExaminationSlot.examiner_id == User.id
        )
        .outerjoin(
            Booking,
            Booking.slot_id == ExaminationSlot.id
        )
        .filter(User.role == "Examiner")
        .group_by(User.id, User.name)
        .all()
    )

    return render_template(
        "admin_dashboard.html",
        total_courses=total_courses,
        total_examinations=total_examinations,
        total_examiners=total_examiners,
        total_students=total_students,
        total_slots=total_slots,
        total_bookings=total_bookings,
        booked_count=booked_count,
        completed_count=completed_count,
        cancelled_count=cancelled_count,
        examination_stats=examination_stats,
        examiner_workload=examiner_workload
    )




@auth_bp.route("/student/dashboard")
@login_required
def student_dashboard():
    if current_user.role != "Student":
        abort(403)

    from datetime import datetime
    from app.models import ExaminationSlot, Booking

    today = datetime.now().date()

    # Get upcoming active examination slots.
    upcoming_slots = ExaminationSlot.query.filter(
        ExaminationSlot.is_active.is_(True),
        ExaminationSlot.slot_date >= today
    ).order_by(
        ExaminationSlot.slot_date.asc(),
        ExaminationSlot.start_time.asc()
    ).all()

    upcoming_examinations = []

    for slot in upcoming_slots:
        if not slot.examination or not slot.examination.is_active:
            continue

        booked_count = Booking.query.filter_by(
            slot_id=slot.id,
            status="Booked"
        ).count()

        if booked_count < slot.capacity:
            upcoming_examinations.append(slot)

    # Get all bookings belonging to the current student.
    student_bookings = Booking.query.filter_by(
        student_id=current_user.id
    ).order_by(
        Booking.booking_date.asc()
    ).all()

    # Chart 1: Examination history by booking status.
    status_labels = ["Booked", "Completed", "Cancelled"]

    status_counts = [
        sum(
            1 for booking in student_bookings
            if booking.status == status
        )
        for status in status_labels
    ]

    # Chart 2: Booking trends by examination.
    booking_data = {}

    for booking in student_bookings:
        if booking.status == "Cancelled":
            continue

        title = (
            booking.slot.examination.title
            if booking.slot and booking.slot.examination
            else "Unknown Examination"
        )

        booking_data[title] = (
            booking_data.get(title, 0) + 1
        )

    booking_labels = list(booking_data.keys())
    booking_counts = list(booking_data.values())

    # Chart 3: Examination results.
    # Include the slot date to distinguish repeated examination titles.
    result_bookings = [
        booking for booking in student_bookings
        if booking.status == "Completed"
        and booking.marks_obtained is not None
    ]

    result_labels = [
        (
            f"{booking.slot.examination.title} "
            f"({booking.slot.slot_date})"
            if booking.slot and booking.slot.examination
            else f"Booking {booking.id}"
        )
        for booking in result_bookings
    ]

    result_marks = [
        booking.marks_obtained
        for booking in result_bookings
    ]

    return render_template(
        "student_dashboard.html",
        upcoming_examinations=upcoming_examinations,
        status_labels=status_labels,
        status_counts=status_counts,
        booking_labels=booking_labels,
        booking_counts=booking_counts,
        result_labels=result_labels,
        result_marks=result_marks
    )



@auth_bp.route("/examiner/dashboard")
@login_required
def examiner_dashboard():
    if current_user.role != "Examiner":
        abort(403)

    if not current_user.is_approved:
        logout_user()
        flash("Your examiner account is awaiting approval.")
        return redirect(url_for("auth.login"))

    from app.models import ExaminationSlot, Booking

    # Get slots assigned to the logged-in examiner.
    assigned_slots = ExaminationSlot.query.filter_by(
        examiner_id=current_user.id
    ).order_by(
        ExaminationSlot.slot_date.asc(),
        ExaminationSlot.start_time.asc()
    ).all()

    assigned_slot_ids = [slot.id for slot in assigned_slots]

    total_slots = len(assigned_slots)

    # Count distinct examinations assigned to this examiner.
    total_examinations = len({
        slot.examination_id for slot in assigned_slots
    })

    # Initialize dashboard statistics.
    total_bookings = 0
    evaluated_count = 0
    pending_evaluations = 0
    completed_examinations = 0

    # Store bookings for the assigned slots.
    all_bookings = []

    if assigned_slot_ids:
        all_bookings = Booking.query.filter(
            Booking.slot_id.in_(assigned_slot_ids)
        ).all()

        total_bookings = len(all_bookings)

        # Completed bookings with marks are evaluated.
        evaluated_count = sum(
            1 for booking in all_bookings
            if booking.status == "Completed"
            and booking.marks_obtained is not None
        )

        # Completed bookings without marks are pending evaluation.
        pending_evaluations = sum(
            1 for booking in all_bookings
            if booking.status == "Completed"
            and booking.marks_obtained is None
        )

        # Count assigned examinations with at least one completed booking.
        completed_examinations = len({
            booking.slot.examination_id
            for booking in all_bookings
            if booking.status == "Completed"
            and booking.slot is not None
            and booking.slot.examination_id is not None
        })

    # Chart 1: Evaluation status.
    evaluation_labels = ["Evaluated", "Pending"]
    evaluation_counts = [
        evaluated_count,
        pending_evaluations
    ]

    # Chart 2: Unique participants per examination.
    participant_data = {}

    for slot in assigned_slots:
        if not slot.examination:
            continue

        examination_id = slot.examination_id
        examination_title = slot.examination.title

        if examination_id not in participant_data:
            participant_data[examination_id] = {
                "title": examination_title,
                "student_ids": set()
            }

    for booking in all_bookings:
        if (
            booking.slot
            and booking.slot.examination
            and booking.status != "Cancelled"
        ):
            examination_id = booking.slot.examination_id

            if examination_id in participant_data:
                participant_data[examination_id][
                    "student_ids"
                ].add(booking.student_id)

    participant_labels = [
        item["title"]
        for item in participant_data.values()
    ]

    participant_counts = [
        len(item["student_ids"])
        for item in participant_data.values()
    ]

    # Chart 3: Bookings per assigned examination slot.
    slot_labels = []
    slot_booking_counts = []

    bookings_by_slot = {}

    for booking in all_bookings:
        bookings_by_slot.setdefault(
            booking.slot_id, 0
        )

        if booking.status != "Cancelled":
            bookings_by_slot[booking.slot_id] += 1

    for slot in assigned_slots:
        slot_labels.append(
            f"Slot {slot.id} - {slot.slot_date}"
        )

        slot_booking_counts.append(
            bookings_by_slot.get(slot.id, 0)
        )

    return render_template(
        "examiner_dashboard.html",
        assigned_slots=assigned_slots,
        total_slots=total_slots,
        total_examinations=total_examinations,
        total_bookings=total_bookings,
        pending_evaluations=pending_evaluations,
        evaluated_count=evaluated_count,
        completed_examinations=completed_examinations,
        evaluation_labels=evaluation_labels,
        evaluation_counts=evaluation_counts,
        participant_labels=participant_labels,
        participant_counts=participant_counts,
        slot_labels=slot_labels,
        slot_booking_counts=slot_booking_counts
    )



@auth_bp.route("/examiner/slots/<int:slot_id>/bookings")
@login_required
def examiner_slot_bookings(slot_id):
    from app.models import ExaminationSlot, Booking

    if current_user.role != "Examiner":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    if not current_user.is_approved:
        flash("Your examiner account is awaiting approval.")
        return redirect(url_for("auth.examiner_dashboard"))

    slot = ExaminationSlot.query.filter_by(
        id=slot_id,
        examiner_id=current_user.id
    ).first_or_404()

    bookings = Booking.query.filter_by(
        slot_id=slot.id
    ).order_by(Booking.id.asc()).all()

    return render_template(
        "examiner_slot_bookings.html",
        slot=slot,
        bookings=bookings
    )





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

    search_query = request.args.get("search", "").strip()

    users_query = User.query

    if search_query:
        users_query = users_query.filter(
            db.or_(
                User.name.ilike(f"%{search_query}%"),
                User.email.ilike(f"%{search_query}%"),
                User.role.ilike(f"%{search_query}%"),
                User.id == int(search_query)
                if search_query.isdigit()
                else db.false()
            )
        )

    users = users_query.order_by(User.id.asc()).all()

    return render_template(
        "manage_users.html",
        users=users,
        search_query=search_query
    )



@auth_bp.route("/admin/users/<int:user_id>/deactivate", methods=["POST"])
@login_required
def deactivate_user(user_id):
    if current_user.role != "Admin":
        flash("You are not authorized to perform this action.")
        return redirect(url_for("home"))

    user = User.query.get_or_404(user_id)

    if user.role == "Admin":
        flash("Admin accounts cannot be deactivated here.")
    elif user.id == current_user.id:
        flash("You cannot deactivate your own account.")
    else:
        user.is_active = False
        db.session.commit()
        flash("User deactivated successfully.")

    return redirect(url_for("auth.manage_users"))


@auth_bp.route("/admin/users/<int:user_id>/reactivate", methods=["POST"])
@login_required
def reactivate_user(user_id):
    if current_user.role != "Admin":
        flash("You are not authorized to perform this action.")
        return redirect(url_for("home"))

    user = User.query.get_or_404(user_id)

    if user.role == "Admin":
        flash("Admin accounts cannot be changed here.")
    else:
        user.is_active = True
        db.session.commit()
        flash("User reactivated successfully.")

    return redirect(url_for("auth.manage_users"))




@auth_bp.route("/admin/courses", methods=["GET", "POST"])
@login_required
def manage_courses():
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    from app.models import Course

    if request.method == "POST":
        course_name = request.form.get("course_name", "").strip()
        course_code = request.form.get("course_code", "").strip().upper()
        description = request.form.get("description", "").strip()

        if not course_name or not course_code:
            flash("Course name and code are required.")
        elif Course.query.filter_by(course_code=course_code).first():
            flash("This course code already exists.")
        else:
            course = Course(
                course_name=course_name,
                course_code=course_code,
                description=description
            )
            db.session.add(course)
            db.session.commit()
            flash("Course created successfully!")

        return redirect(url_for("auth.manage_courses"))

    courses = Course.query.order_by(Course.id.asc()).all()
    return render_template("manage_courses.html", courses=courses)


@auth_bp.route("/admin/courses/edit/<int:course_id>", methods=["GET", "POST"])
@login_required
def edit_course(course_id):
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    from app.models import Course

    course = Course.query.get_or_404(course_id)

    if request.method == "POST":
        course_name = request.form.get("course_name", "").strip()
        course_code = request.form.get("course_code", "").strip().upper()
        description = request.form.get("description", "").strip()

        existing_course = Course.query.filter(
            Course.course_code == course_code,
            Course.id != course.id
        ).first()

        if not course_name or not course_code:
            flash("Course name and code are required.")
        elif existing_course:
            flash("This course code already exists.")
        else:
            course.course_name = course_name
            course.course_code = course_code
            course.description = description

            db.session.commit()
            flash("Course updated successfully!")
            return redirect(url_for("auth.manage_courses"))

    return render_template("edit_course.html", course=course)


@auth_bp.route("/admin/courses/deactivate/<int:course_id>", methods=["POST"])
@login_required
def deactivate_course(course_id):
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    from app.models import Course

    course = Course.query.get_or_404(course_id)
    course.is_active = False

    db.session.commit()
    flash("Course deactivated successfully!")

    return redirect(url_for("auth.manage_courses"))


@auth_bp.route("/admin/courses/reactivate/<int:course_id>", methods=["POST"])
@login_required
def reactivate_course(course_id):
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    from app.models import Course

    course = Course.query.get_or_404(course_id)
    course.is_active = True

    db.session.commit()
    flash("Course reactivated successfully!")

    return redirect(url_for("auth.manage_courses"))





@auth_bp.route("/admin/examinations", methods=["GET", "POST"])
@login_required
def manage_examinations():
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    from datetime import datetime
    from app.models import Course, Examination

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        course_id = request.form.get("course_id", type=int)
        duration = request.form.get("duration_minutes", type=int)
        total_marks = request.form.get("total_marks", type=int)

        start_value = request.form.get("start_datetime", "").strip()
        end_value = request.form.get("end_datetime", "").strip()

        start_datetime = None
        end_datetime = None
        timeline_error = False

        if start_value:
            try:
                start_datetime = datetime.strptime(
                    start_value, "%Y-%m-%dT%H:%M"
                )
            except ValueError:
                flash("Please enter a valid start date and time.")
                timeline_error = True

        if end_value:
            try:
                end_datetime = datetime.strptime(
                    end_value, "%Y-%m-%dT%H:%M"
                )
            except ValueError:
                flash("Please enter a valid end date and time.")
                timeline_error = True

        if not title or not course_id or not duration or not total_marks:
            flash("Please complete all required fields.")

        elif duration <= 0 or total_marks <= 0:
            flash("Duration and total marks must be positive.")

        elif not Course.query.filter_by(
            id=course_id, is_active=True
        ).first():
            flash("Please select an active course.")

        elif timeline_error:
            pass

        elif (
            start_datetime
            and end_datetime
            and end_datetime <= start_datetime
        ):
            flash("End date and time must be after the start date and time.")

        elif bool(start_datetime) != bool(end_datetime):
            flash("Please provide both start and end date/time.")

        else:
            examination = Examination(
                title=title,
                description=description,
                course_id=course_id,
                duration_minutes=duration,
                total_marks=total_marks,
                start_datetime=start_datetime,
                end_datetime=end_datetime
            )

            db.session.add(examination)
            db.session.commit()

            flash("Examination created successfully!")
            return redirect(url_for("auth.manage_examinations"))

    # Search examinations by title.
    search_query = request.args.get("search", "").strip()

    examinations_query = Examination.query

    if search_query:
        search_filters = [
            Examination.title.ilike(f"%{search_query}%")
        ]

        if search_query.isdigit():
            search_filters.append(
                Examination.id == int(search_query)
            )

        examinations_query = examinations_query.filter(
            db.or_(*search_filters)
        )


    examinations = examinations_query.order_by(
        Examination.id.asc()
    ).all()

    courses = Course.query.filter_by(is_active=True).all()

    return render_template(
        "manage_examinations.html",
        examinations=examinations,
        courses=courses,
        search_query=search_query
    )




@auth_bp.route(
    "/admin/examinations/edit/<int:examination_id>",
    methods=["GET", "POST"]
)
@login_required
def edit_examination(examination_id):
    if current_user.role != "Admin":
        abort(403)

    from datetime import datetime
    from app.models import Course, Examination

    examination = Examination.query.get_or_404(examination_id)

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        course_id = request.form.get("course_id", type=int)
        duration = request.form.get("duration_minutes", type=int)
        total_marks = request.form.get("total_marks", type=int)

        start_value = request.form.get("start_datetime", "").strip()
        end_value = request.form.get("end_datetime", "").strip()

        start_datetime = None
        end_datetime = None
        timeline_error = False

        if start_value:
            try:
                start_datetime = datetime.strptime(
                    start_value, "%Y-%m-%dT%H:%M"
                )
            except ValueError:
                flash("Please enter a valid start date and time.")
                timeline_error = True

        if end_value:
            try:
                end_datetime = datetime.strptime(
                    end_value, "%Y-%m-%dT%H:%M"
                )
            except ValueError:
                flash("Please enter a valid end date and time.")
                timeline_error = True

        course = Course.query.filter_by(
            id=course_id, is_active=True
        ).first() if course_id else None

        if not title or not course or not duration or not total_marks:
            flash("Please complete all required fields.")

        elif duration <= 0 or total_marks <= 0:
            flash("Duration and total marks must be positive.")

        elif timeline_error:
            pass

        elif bool(start_datetime) != bool(end_datetime):
            flash("Please provide both start and end date/time.")

        elif (
            start_datetime
            and end_datetime
            and end_datetime <= start_datetime
        ):
            flash("End date and time must be after the start date and time.")

        else:
            examination.title = title
            examination.description = description
            examination.course_id = course.id
            examination.duration_minutes = duration
            examination.total_marks = total_marks
            examination.start_datetime = start_datetime
            examination.end_datetime = end_datetime

            db.session.commit()
            flash("Examination updated successfully!")
            return redirect(url_for("auth.manage_examinations"))

    courses = Course.query.filter_by(is_active=True).all()

    return render_template(
        "edit_examination.html",
        examination=examination,
        courses=courses
    )



@auth_bp.route(
    "/admin/examinations/deactivate/<int:examination_id>",
    methods=["POST"]
)
@login_required
def deactivate_examination(examination_id):
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    from app.models import Examination

    examination = Examination.query.get_or_404(examination_id)
    examination.is_active = False

    db.session.commit()

    flash("Examination deactivated successfully!")
    return redirect(url_for("auth.manage_examinations"))



@auth_bp.route(
    "/admin/examinations/reactivate/<int:examination_id>",
    methods=["POST"]
)
@login_required
def reactivate_examination(examination_id):
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    from app.models import Examination

    examination = Examination.query.get_or_404(examination_id)
    examination.is_active = True

    db.session.commit()

    flash("Examination reactivated successfully!")
    return redirect(url_for("auth.manage_examinations"))





@auth_bp.route(
    "/admin/examinations/<int:examination_id>/rubrics",
    methods=["GET", "POST"]
)
@login_required
def manage_rubrics(examination_id):
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    from app.models import Examination, ExaminationRubric

    examination = Examination.query.get_or_404(examination_id)

    if request.method == "POST":
        criterion = request.form.get("criterion", "").strip()
        description = request.form.get("description", "").strip()
        maximum_marks = request.form.get("maximum_marks", type=int)

        if not criterion or maximum_marks is None:
            flash("Please complete all required fields.")

        elif maximum_marks <= 0:
            flash("Maximum marks must be positive.")

        else:
            print("RUBRIC VALIDATION ROUTE IS RUNNING")
            current_total = db.session.query(
                db.func.coalesce(
                    db.func.sum(ExaminationRubric.maximum_marks), 0
                )
            ).filter_by(examination_id=examination.id).scalar()
            print("CURRENT RUBRIC TOTAL:", current_total)
            print("EXAMINATION TOTAL:", examination.total_marks)
            print("NEW RUBRIC MARKS:", maximum_marks)

            if current_total + maximum_marks > examination.total_marks:
                flash(
                    f"Cannot add rubric. The examination allows "
                    f"{examination.total_marks} marks, but "
                    f"{current_total} marks are already assigned."
                )
            else:
                rubric = ExaminationRubric(
                    examination_id=examination.id,
                    criterion=criterion,
                    description=description,
                    maximum_marks=maximum_marks
                )

                db.session.add(rubric)
                db.session.commit()

                flash("Rubric added successfully!")
                return redirect(
                    url_for(
                        "auth.manage_rubrics",
                        examination_id=examination.id
                    )
                )

    rubrics = ExaminationRubric.query.filter_by(
        examination_id=examination.id
    ).all()

    return render_template(
        "manage_rubrics.html",
        examination=examination,
        rubrics=rubrics
    )



@auth_bp.route(
    "/admin/rubrics/delete/<int:rubric_id>",
    methods=["POST"]
)
@login_required
def delete_rubric(rubric_id):
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    from app.models import ExaminationRubric

    rubric = ExaminationRubric.query.get_or_404(rubric_id)
    examination_id = rubric.examination_id

    db.session.delete(rubric)
    db.session.commit()

    flash("Rubric deleted successfully!")

    return redirect(
        url_for(
            "auth.manage_rubrics",
            examination_id=examination_id
        )
    )



@auth_bp.route("/admin/bookings")
@login_required
def manage_bookings():
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    from app.models import Booking

    search_query = request.args.get("search", "").strip()

    bookings_query = Booking.query.join(
        Booking.student
    ).join(
        Booking.slot
    ).join(
        Booking.slot.property.mapper.class_.examination
    )

    if search_query:
        search_filters = [
            User.name.ilike(f"%{search_query}%"),
            User.email.ilike(f"%{search_query}%")
        ]

        if search_query.isdigit():
            search_filters.append(
                Booking.id == int(search_query)
            )

        bookings_query = bookings_query.filter(
            db.or_(*search_filters)
        )


    bookings = bookings_query.order_by(
        Booking.id.asc()
    ).all()

    return render_template(
        "manage_bookings.html",
        bookings=bookings,
        search_query=search_query
    )



@auth_bp.route("/admin/slots", methods=["GET", "POST"])
@login_required
def manage_slots():
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    from datetime import datetime
    from app.models import Examination, ExaminationSlot

    if request.method == "POST":
        examination_id = request.form.get("examination_id", type=int)
        examiner_id = request.form.get("examiner_id", type=int)
        slot_date_value = request.form.get("slot_date", "").strip()
        start_time_value = request.form.get("start_time", "").strip()
        end_time_value = request.form.get("end_time", "").strip()
        capacity = request.form.get("capacity", type=int)

        examination = Examination.query.filter_by(
            id=examination_id, is_active=True
        ).first()

        if examination and not examination.slot_creation_open:
            flash("Slot creation is currently closed for this examination.")
            return redirect(url_for("auth.manage_slots"))


        examiner = User.query.filter_by(
            id=examiner_id,
            role="Examiner",
            is_active=True,
            is_approved=True
        ).first()

        try:
            slot_date = datetime.strptime(
                slot_date_value, "%Y-%m-%d"
            ).date()
            start_time = datetime.strptime(
                start_time_value, "%H:%M"
            ).time()
            end_time = datetime.strptime(
                end_time_value, "%H:%M"
            ).time()
        except ValueError:
            flash("Please enter a valid date and time.")
            return redirect(url_for("auth.manage_slots"))

        
        if not examination or not examiner:
            flash("Select a valid examination and approved examiner.")
        elif slot_date < datetime.now().date():
            flash("Slot date cannot be in the past.")
        elif capacity is None or capacity <= 0:
            flash("Capacity must be greater than zero.")
        elif end_time <= start_time:
            flash("End time must be later than start time.")
        else:
            slot = ExaminationSlot(
                examination_id=examination.id,
                examiner_id=examiner.id,
                slot_date=slot_date,
                start_time=start_time,
                end_time=end_time,
                capacity=capacity
            )

            db.session.add(slot)
            db.session.commit()

            flash("Examination slot created successfully.")
            return redirect(url_for("auth.manage_slots"))


    examinations = Examination.query.filter_by(
        is_active=True
    ).all()

    examiners = User.query.filter_by(
        role="Examiner",
        is_active=True,
        is_approved=True
    ).all()

    slots = ExaminationSlot.query.order_by(
        ExaminationSlot.slot_date.asc(),
        ExaminationSlot.start_time.asc()
    ).all()

    return render_template(
        "manage_slots.html",
        examinations=examinations,
        examiners=examiners,
        slots=slots
    )




@auth_bp.route("/admin/slots/<int:slot_id>/toggle", methods=["POST"])
@login_required
def toggle_slot(slot_id):
    if current_user.role != "Admin":
        flash("You are not authorized to perform this action.")
        return redirect(url_for("home"))

    from app.models import ExaminationSlot, Booking

    slot = ExaminationSlot.query.get_or_404(slot_id)

    # Prevent deactivation if students have already booked this slot.
    if slot.is_active:
        existing_bookings = Booking.query.filter_by(
            slot_id=slot.id
        ).first()

        if existing_bookings:
            flash(
                "This slot cannot be deactivated because it has "
                "existing student bookings."
            )
            return redirect(url_for("auth.manage_slots"))

    slot.is_active = not slot.is_active
    db.session.commit()

    if slot.is_active:
        flash("Examination slot activated successfully.")
    else:
        flash("Examination slot deactivated successfully.")

    return redirect(url_for("auth.manage_slots"))



@auth_bp.route("/admin/slots/<int:slot_id>/edit", methods=["GET", "POST"])
@login_required
def edit_slot(slot_id):
    from datetime import datetime
    from app.models import ExaminationSlot, User

    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    slot = ExaminationSlot.query.get_or_404(slot_id)

    # Editing is allowed only before student booking opens.
    if slot.examination.booking_open:
        flash("This slot cannot be edited after student booking opens.")
        return redirect(url_for("auth.manage_slots"))

    examiners = User.query.filter_by(
        role="Examiner",
        is_active=True,
        is_approved=True
    ).all()

    if request.method == "POST":
        slot_date_value = request.form.get("slot_date", "").strip()
        start_time_value = request.form.get("start_time", "").strip()
        end_time_value = request.form.get("end_time", "").strip()
        examiner_id = request.form.get("examiner_id", type=int)
        capacity = request.form.get("capacity", type=int)

        try:
            slot_date = datetime.strptime(
                slot_date_value, "%Y-%m-%d"
            ).date()
            start_time = datetime.strptime(
                start_time_value, "%H:%M"
            ).time()
            end_time = datetime.strptime(
                end_time_value, "%H:%M"
            ).time()
        except ValueError:
            flash("Please enter a valid date and time.")
            return render_template(
                "edit_slot.html", slot=slot, examiners=examiners
            )

        examiner = User.query.filter_by(
            id=examiner_id,
            role="Examiner",
            is_active=True,
            is_approved=True
        ).first()

        if not examiner:
            flash("Please select a valid approved examiner.")
        elif slot_date < datetime.now().date():
            flash("Slot date cannot be in the past.")
        elif capacity is None or capacity <= 0:
            flash("Capacity must be greater than zero.")
        elif end_time <= start_time:
            flash("End time must be later than start time.")
        else:
            slot.slot_date = slot_date
            slot.start_time = start_time
            slot.end_time = end_time
            slot.examiner_id = examiner.id
            slot.capacity = capacity

            from app import db
            db.session.commit()

            flash("Examination slot updated successfully.")
            return redirect(url_for("auth.manage_slots"))

    return render_template(
        "edit_slot.html",
        slot=slot,
        examiners=examiners
    )




@auth_bp.route(
    "/admin/bookings/<int:booking_id>/reschedule",
    methods=["GET", "POST"]
)
@login_required
def reschedule_booking(booking_id):
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    from app.models import Booking, ExaminationSlot

    booking = Booking.query.get_or_404(booking_id)

    if booking.status != "Booked":
        flash("Only booked examinations can be rescheduled.")
        return redirect(url_for("auth.manage_bookings"))

    if request.method == "POST":
        slot_id = request.form.get("slot_id", type=int)

        new_slot = ExaminationSlot.query.filter_by(
            id=slot_id,
            is_active=True
        ).first()

        if not new_slot:
            flash("Please select a valid active slot.")
        elif new_slot.examination_id != booking.slot.examination_id:
            flash("You can only reschedule to a slot for the same examination.")
        elif new_slot.id == booking.slot_id:
            flash("Please select a different slot.")
        else:
            existing_booking = Booking.query.filter_by(
                student_id=booking.student_id,
                slot_id=new_slot.id
            ).first()

            booked_count = Booking.query.filter_by(
                slot_id=new_slot.id,
                status="Booked"
            ).count()

            if existing_booking:
                flash("This student already has a booking for that slot.")
            elif booked_count >= new_slot.capacity:
                flash("The selected slot has no available capacity.")
            else:
                booking.slot_id = new_slot.id
                db.session.commit()

                flash("Booking rescheduled successfully.")
                return redirect(url_for("auth.manage_bookings"))

    available_slots = ExaminationSlot.query.filter_by(
        examination_id=booking.slot.examination_id,
        is_active=True
    ).order_by(
        ExaminationSlot.slot_date.asc(),
        ExaminationSlot.start_time.asc()
    ).all()

    available_slots = [
        slot for slot in available_slots
        if slot.id == booking.slot_id
        or Booking.query.filter_by(
            slot_id=slot.id,
            status="Booked"
        ).count() < slot.capacity
    ]

    return render_template(
        "reschedule_booking.html",
        booking=booking,
        available_slots=available_slots
    )






@auth_bp.route("/student/bookings", methods=["GET", "POST"])
@login_required
def student_bookings():
    if current_user.role != "Student":
        flash("Only students can book examination slots.")
        return redirect(url_for("home"))

    from datetime import datetime
    from app.models import Booking, ExaminationSlot

    # Handle slot booking
    if request.method == "POST":
        slot_id = request.form.get("slot_id", type=int)

        slot = ExaminationSlot.query.filter_by(
            id=slot_id,
            is_active=True
        ).first()

        if not slot:
            flash("Please select a valid active slot.")
            return redirect(url_for("auth.student_bookings"))

        examination = slot.examination
        from datetime import datetime

        slot_start = datetime.combine(
            slot.slot_date,
            slot.start_time
        )

        if datetime.now() >= slot_start:
            flash("You cannot book a slot that has already started.")
            return redirect(url_for("auth.student_bookings"))

        if not examination.is_active:
            flash("This examination is not available.")
            return redirect(url_for("auth.student_bookings"))

        if not examination.booking_open:
            flash(
                "Student booking is currently closed "
                "for this examination."
            )
            return redirect(url_for("auth.student_bookings"))

        
        
        # Check whether a booking record already exists for this student and slot
        existing_booking = Booking.query.filter_by(
            student_id=current_user.id,
            slot_id=slot.id
        ).first()

        if existing_booking:
            # Block booking if the previous booking is still active
            if existing_booking.status == "Booked":
                flash("You have already booked this slot.")
                return redirect(url_for("auth.student_bookings"))

            # Allow a cancelled booking to be booked again
            if existing_booking.status == "Cancelled":

                booked_count = Booking.query.filter_by(
                    slot_id=slot.id,
                    status="Booked"
                ).count()

                if booked_count >= slot.capacity:
                    flash("This slot is fully booked.")
                    return redirect(url_for("auth.student_bookings"))

                existing_booking.status = "Booked"
                existing_booking.booking_date = datetime.now()
                existing_booking.marks_obtained = None
                existing_booking.feedback = None

                db.session.commit()

                flash("Examination slot booked successfully.")
                return redirect(url_for("auth.student_bookings"))

            # Do not allow rebooking a completed examination
            flash("You cannot book this slot because it is already completed.")
            return redirect(url_for("auth.student_bookings"))

        # Check available capacity
        booked_count = Booking.query.filter_by(
            slot_id=slot.id,
            status="Booked"
        ).count()

        if booked_count >= slot.capacity:
            flash("This slot is fully booked.")
            return redirect(url_for("auth.student_bookings"))

        # Create a new booking if no previous record exists
        booking = Booking(
            student_id=current_user.id,
            slot_id=slot.id,
            status="Booked"
        )

        db.session.add(booking)
        db.session.commit()

        flash("Examination slot booked successfully.")
        return redirect(url_for("auth.student_bookings"))

    # Read search and filter values
    search_query = request.args.get("search", "").strip().casefold()
    course_filter = request.args.get("course", "").strip()

    # Fetch active slots in chronological order
    slots = ExaminationSlot.query.filter_by(
        is_active=True
    ).order_by(
        ExaminationSlot.slot_date.asc(),
        ExaminationSlot.start_time.asc()
    ).all()

    available_slots = []
    course_options_dict = {}

    # Filter each slot exactly once
    for slot in slots:
        examination = slot.examination

        # Skip inactive examinations
        if not examination.is_active:
            continue

        # Only show examinations open for booking
        if not examination.booking_open:
            continue

        # Collect course options
        if examination.course:
            course_options_dict[examination.course_id] = (
                examination.course.course_name
            )

        # Search by examination title
        normalized_search = " ".join(search_query.split())
        normalized_title = " ".join(
            examination.title.casefold().split()
        )

        if normalized_search:
            search_words = normalized_search.split()
            title_words = normalized_title.split()

            # Match individual words, including basic/basics
            matches_search = all(
                any(word in title_word for title_word in title_words)
                for word in search_words
            )

            if not matches_search:
                continue

        # Filter by course
        if (
            course_filter
            and str(examination.course_id) != course_filter
        ):
            continue

        # Count active bookings for this slot
        booked_count = Booking.query.filter_by(
            slot_id=slot.id,
            status="Booked"
        ).count()

        # Add the slot only once if seats are available
        if booked_count < slot.capacity:
            available_slots.append(slot)

    # Prepare course dropdown options
    course_options = [
        {"id": course_id, "name": course_name}
        for course_id, course_name in sorted(
            course_options_dict.items(),
            key=lambda item: item[1].casefold()
        )
    ]

    # Fetch the current student's bookings
    my_bookings = Booking.query.filter_by(
        student_id=current_user.id
    ).order_by(
        Booking.id.desc()
    ).all()

    return render_template(
        "student_bookings.html",
        slots=available_slots,
        my_bookings=my_bookings,
        search_query=request.args.get("search", "").strip(),
        course_filter=course_filter,
        courses=course_options
    )




@auth_bp.route("/student/my-bookings")
@login_required
def my_bookings():
    from datetime import datetime
    from app.models import Booking

    if current_user.role != "Student":
        flash("Only students can view their bookings.")
        return redirect(url_for("home"))

    bookings = Booking.query.filter_by(
        student_id=current_user.id
    ).order_by(
        Booking.id.desc()
    ).all()

    now = datetime.now()

    for booking in bookings:
        slot_start = datetime.combine(
            booking.slot.slot_date,
            booking.slot.start_time
        )

        booking.can_cancel = (
            booking.status == "Booked"
            and now < slot_start
        )

    return render_template(
        "my_bookings.html",
        bookings=bookings
    )




@auth_bp.route(
    "/student/bookings/<int:booking_id>/cancel",
    methods=["POST"]
)
@login_required
def cancel_booking(booking_id):
    from datetime import datetime
    from app.models import Booking

    if current_user.role != "Student":
        flash("Only students can cancel their bookings.")
        return redirect(url_for("home"))

    booking = Booking.query.filter_by(
        id=booking_id,
        student_id=current_user.id
    ).first_or_404()

    if booking.status != "Booked":
        flash("Only active bookings can be cancelled.")
        return redirect(url_for("auth.student_bookings"))

    slot = booking.slot

    # Use the actual booked slot's start date and time.
    slot_start = datetime.combine(
        slot.slot_date,
        slot.start_time
    )

    if datetime.now() >= slot_start:
        flash("Bookings cannot be cancelled after the slot starts.")
        return redirect(url_for("auth.student_bookings"))

    booking.status = "Cancelled"
    db.session.commit()

    flash("Examination booking cancelled successfully.")
    return redirect(url_for("auth.student_bookings"))




@auth_bp.route(
    "/admin/slots/<int:slot_id>/reassign-examiner",
    methods=["GET", "POST"]
)
@login_required
def reassign_examiner(slot_id):
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    from app.models import ExaminationSlot

    slot = ExaminationSlot.query.get_or_404(slot_id)

    if request.method == "POST":
        examiner_id = request.form.get("examiner_id", type=int)

        examiner = User.query.filter_by(
            id=examiner_id,
            role="Examiner",
            is_active=True,
            is_approved=True
        ).first()

        if not examiner:
            flash("Please select a valid, approved examiner.")
        elif examiner.id == slot.examiner_id:
            flash("This examiner is already assigned to the slot.")
        else:
            slot.examiner_id = examiner.id
            db.session.commit()

            flash("Examiner reassigned successfully.")
            return redirect(url_for("auth.manage_slots"))

    examiners = User.query.filter_by(
        role="Examiner",
        is_active=True,
        is_approved=True
    ).order_by(User.name.asc()).all()

    return render_template(
        "reassign_examiner.html",
        slot=slot,
        examiners=examiners
    )



@auth_bp.route("/admin/history")
@login_required
def examination_history():
    if current_user.role != "Admin":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    from app.models import Booking, Examination

    examinations = Examination.query.order_by(
        Examination.id.asc()
    ).all()

    bookings = Booking.query.order_by(
        Booking.booking_date.desc()
    ).all()

    return render_template(
        "examination_history.html",
        examinations=examinations,
        bookings=bookings
    )



@auth_bp.route("/student/examination-history")
@login_required
def student_examination_history():
    from app.models import Booking

    if current_user.role != "Student":
        flash("Only students can view their examination history.")
        return redirect(url_for("home"))

    bookings = Booking.query.filter_by(
        student_id=current_user.id
    ).order_by(
        Booking.booking_date.desc()
    ).all()

    return render_template(
        "student_examination_history.html",
        bookings=bookings
    )




@auth_bp.route(
    "/admin/examinations/<int:examination_id>/toggle-setting/<string:setting>",
    methods=["POST"]
)
@login_required
def toggle_examination_setting(examination_id, setting):
    if current_user.role != "Admin":
        flash("You are not authorized to perform this action.")
        return redirect(url_for("home"))

    from app.models import Examination

    examination = Examination.query.get_or_404(examination_id)

    if setting == "slot_creation":
        examination.slot_creation_open = (
            not examination.slot_creation_open
        )

        if examination.slot_creation_open:
            message = "Slot creation opened."
        else:
            message = "Slot creation closed."

    elif setting == "booking":
        examination.booking_open = not examination.booking_open

        if examination.booking_open:
            message = "Student booking opened."
        else:
            message = "Student booking closed."

    else:
        flash("Invalid setting.")
        return redirect(url_for("auth.manage_examinations"))

    db.session.commit()
    flash(message)

    return redirect(url_for("auth.manage_examinations"))



@auth_bp.route(
    "/examiner/bookings/<int:booking_id>/evaluate",
    methods=["GET", "POST"]
)
@login_required
def evaluate_booking(booking_id):
    import math

    from flask import current_app
    from app.models import Booking, BookingRubricScore

    # 1. Check examiner role and approval.
    if current_user.role != "Examiner":
        abort(403)

    if not current_user.is_approved:
        flash("Your examiner account is awaiting approval.")
        return redirect(url_for("auth.login"))

    # 2. Ensure the booking belongs to a slot assigned to this examiner.
    booking = Booking.query.join(Booking.slot).filter(
        Booking.id == booking_id,
        Booking.slot.has(examiner_id=current_user.id)
    ).first_or_404()

    # 3. Reject bookings that cannot be evaluated.
    if booking.status == "Cancelled":
        flash("Cancelled bookings cannot be evaluated.")
        return redirect(
            url_for(
                "auth.examiner_slot_bookings",
                slot_id=booking.slot_id
            )
        )

    examination = booking.slot.examination
    total_marks = examination.total_marks
    rubrics = examination.rubrics

    if not rubrics:
        flash("No evaluation rubrics are configured for this examination.")
        return redirect(
            url_for(
                "auth.examiner_slot_bookings",
                slot_id=booking.slot_id
            )
        )

    # 4. Load existing rubric scores.
    saved_scores = {
        score.rubric_id: score
        for score in booking.rubric_scores
    }

    # Reuse one context for every render_template() call.
    template_context = {
        "booking": booking,
        "total_marks": total_marks,
        "rubrics": rubrics,
        "saved_scores": saved_scores
    }

    # 5. Validate and save submitted evaluation.
    if request.method == "POST":
        feedback = request.form.get("feedback", "").strip()
        rubric_marks = {}
        rubric_total = 0

        for rubric in rubrics:
            field_name = f"rubric_{rubric.id}"
            value = request.form.get(field_name, "").strip()

            try:
                marks = float(value)
            except (ValueError, TypeError):
                flash(
                    f"Enter valid marks for: {rubric.criterion}."
                )
                return render_template(
                    "evaluate_booking.html",
                    **template_context
                )

            if not math.isfinite(marks):
                flash(
                    f"Enter valid finite marks for: "
                    f"{rubric.criterion}."
                )
                return render_template(
                    "evaluate_booking.html",
                    **template_context
                )

            if not 0 <= marks <= rubric.maximum_marks:
                flash(
                    f"Marks for {rubric.criterion} must be "
                    f"between 0 and {rubric.maximum_marks}."
                )
                return render_template(
                    "evaluate_booking.html",
                    **template_context
                )

            rubric_marks[rubric.id] = marks
            rubric_total += marks

        # Ensure the combined score does not exceed examination marks.
        if rubric_total > total_marks:
            flash(
                f"Total rubric marks cannot exceed {total_marks}."
            )
            return render_template(
                "evaluate_booking.html",
                **template_context
            )

        # 6. Update or create rubric scores.
        for rubric in rubrics:
            score = saved_scores.get(rubric.id)

            if score is None:
                score = BookingRubricScore(
                    booking_id=booking.id,
                    rubric_id=rubric.id
                )
                db.session.add(score)

            score.marks_awarded = rubric_marks[rubric.id]

        booking.marks_obtained = rubric_total
        booking.feedback = feedback
        booking.status = "Completed"

        # 7. Commit changes safely.
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()

            current_app.logger.exception(
                "Failed to save booking evaluation."
            )

            flash(
                "Unable to save the evaluation. Please try again."
            )

            # Reload saved scores after rollback.
            saved_scores = {
                score.rubric_id: score
                for score in booking.rubric_scores
            }
            template_context["saved_scores"] = saved_scores

            return render_template(
                "evaluate_booking.html",
                **template_context
            )

        flash("Rubric-based evaluation saved successfully.")

        return redirect(
            url_for(
                "auth.examiner_slot_bookings",
                slot_id=booking.slot_id
            )
        )

    # 8. Display the evaluation form.
    return render_template(
        "evaluate_booking.html",
        **template_context
    )


@auth_bp.route("/examiner/update-profile", methods=["GET", "POST"])
@login_required
def update_examiner_profile():
    from app.models import ExaminerProfile

    if current_user.role != "Examiner":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    if not current_user.is_approved:
        flash("Your examiner account is awaiting approval.")
        return redirect(url_for("auth.examiner_dashboard"))

    profile = ExaminerProfile.query.filter_by(
        user_id=current_user.id
    ).first()

    if profile is None:
        profile = ExaminerProfile(user_id=current_user.id)
        db.session.add(profile)
        db.session.commit()

    if request.method == "POST":
        profile.department = request.form.get("department", "").strip()
        profile.qualification = request.form.get("qualification", "").strip()
        profile.specialization = request.form.get("specialization", "").strip()

        db.session.commit()
        flash("Profile updated successfully.")
        return redirect(url_for("auth.update_examiner_profile"))

    return render_template(
        "update_examiner_profile.html",
        profile=profile
    )



@auth_bp.route("/student/update-profile", methods=["GET", "POST"])
@login_required
def update_student_profile():
    if current_user.role != "Student":
        flash("You are not authorized to access this page.")
        return redirect(url_for("home"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()

        if not name or not email:
            flash("Name and email are required.")
        else:
            existing_user = User.query.filter(
                User.email == email,
                User.id != current_user.id
            ).first()

            if existing_user:
                flash("This email address is already registered.")
            else:
                current_user.name = name
                current_user.email = email
                db.session.commit()

                flash("Profile updated successfully.")
                return redirect(
                    url_for("auth.update_student_profile")
                )

    return render_template("update_student_profile.html")


@auth_bp.route("/student/examination-schedule")
@login_required
def student_examination_schedule():
    from datetime import datetime
    from app.models import ExaminationSlot

    if current_user.role != "Student":
        flash("Only students can view the examination schedule.")
        return redirect(url_for("home"))

    today = datetime.now().date()

    schedule = ExaminationSlot.query.join(
        ExaminationSlot.examination
    ).filter(
        ExaminationSlot.is_active.is_(True),
        ExaminationSlot.slot_date >= today
    ).order_by(
        ExaminationSlot.slot_date.asc(),
        ExaminationSlot.start_time.asc()
    ).all()

    schedule = [
        slot for slot in schedule
        if slot.examination.is_active
    ]

    return render_template(
        "student_examination_schedule.html",
        schedule=schedule
    )



# -------------------------------

# -------------------------------
# API 1: Examination Management
# -------------------------------

from datetime import datetime
from sqlalchemy.exc import SQLAlchemyError


def api_admin_required():
    """Return an API error response if the user is not an Admin."""
    if not current_user.is_authenticated:
        return jsonify({
            "success": False,
            "message": "Authentication required."
        }), 401

    if current_user.role != "Admin":
        return jsonify({
            "success": False,
            "message": "Admin access required."
        }), 403

    return None


@auth_bp.route("/api/examinations", methods=["GET", "POST"])
def api_examinations():
    from app.models import Examination, Course

    # Both reading and creating examinations require Admin access.
    access_error = api_admin_required()
    if access_error:
        return access_error

    # GET: Return examinations.
    if request.method == "GET":
        examinations = Examination.query.all()

        result = []
        for exam in examinations:
            result.append({
                "id": exam.id,
                "title": exam.title,
                "description": exam.description,
                "course_id": exam.course_id,
                "course_name": (
                    exam.course.course_name if exam.course else None
                ),
                "duration_minutes": exam.duration_minutes,
                "total_marks": exam.total_marks,
                "start_datetime": (
                    exam.start_datetime.isoformat()
                    if exam.start_datetime else None
                ),
                "end_datetime": (
                    exam.end_datetime.isoformat()
                    if exam.end_datetime else None
                ),
                "is_active": exam.is_active,
                "booking_open": exam.booking_open
            })

        return jsonify({
            "success": True,
            "count": len(result),
            "examinations": result
        }), 200

    # POST: Create an examination.
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "success": False,
            "message": "A valid JSON object is required."
        }), 400

    required_fields = [
        "title",
        "course_id",
        "duration_minutes",
        "total_marks"
    ]

    missing_fields = [
        field for field in required_fields
        if field not in data
    ]

    if missing_fields:
        return jsonify({
            "success": False,
            "message": "Required fields are missing.",
            "missing_fields": missing_fields
        }), 400

    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        return jsonify({
            "success": False,
            "message": "Title must be a non-empty string."
        }), 400

    # Reject booleans and non-integer numeric values.
    try:
        if isinstance(data["course_id"], bool):
            raise ValueError

        if isinstance(data["duration_minutes"], bool):
            raise ValueError

        if isinstance(data["total_marks"], bool):
            raise ValueError

        course_id = int(data["course_id"])
        duration = int(data["duration_minutes"])
        total_marks = int(data["total_marks"])

        if str(data["course_id"]).strip() != str(course_id):
            raise ValueError

        if str(data["duration_minutes"]).strip() != str(duration):
            raise ValueError

        if str(data["total_marks"]).strip() != str(total_marks):
            raise ValueError

    except (TypeError, ValueError):
        return jsonify({
            "success": False,
            "message": (
                "Course ID, duration, and total marks "
                "must be valid integers."
            )
        }), 400

    if course_id <= 0 or duration <= 0 or total_marks <= 0:
        return jsonify({
            "success": False,
            "message": (
                "Course ID, duration, and total marks "
                "must be positive."
            )
        }), 400

    # Parse optional examination dates.
    start_value = data.get("start_datetime")
    end_value = data.get("end_datetime")

    start_datetime = None
    end_datetime = None

    # Both dates must be supplied together, or both omitted.
    if (start_value is None) != (end_value is None):
        return jsonify({
            "success": False,
            "message": (
                "Provide both start_datetime and end_datetime, "
                "or omit both."
            )
        }), 400

    if start_value is not None:
        if (
            not isinstance(start_value, str)
            or not isinstance(end_value, str)
            or not start_value.strip()
            or not end_value.strip()
        ):
            return jsonify({
                "success": False,
                "message": (
                    "Start and end dates must be valid ISO "
                    "datetime strings."
                )
            }), 400

        try:
            start_datetime = datetime.fromisoformat(start_value)
            end_datetime = datetime.fromisoformat(end_value)
        except ValueError:
            return jsonify({
                "success": False,
                "message": (
                    "Invalid datetime format. Use ISO format, "
                    "for example 2026-11-01T09:00:00."
                )
            }), 400

        # Avoid mixing timezone-aware and timezone-naive values.
        if (
            (start_datetime.tzinfo is None)
            != (end_datetime.tzinfo is None)
        ):
            return jsonify({
                "success": False,
                "message": (
                    "Start and end datetimes must use "
                    "consistent timezone information."
                )
            }), 400

        if end_datetime <= start_datetime:
            return jsonify({
                "success": False,
                "message": (
                    "End datetime must be after start datetime."
                )
            }), 400

    course = db.session.get(Course, course_id)

    if not course or not course.is_active:
        return jsonify({
            "success": False,
            "message": (
                "The selected course does not exist or is inactive."
            )
        }), 400

    examination = Examination(
        title=title.strip(),
        description=data.get("description"),
        course_id=course_id,
        duration_minutes=duration,
        total_marks=total_marks,
        start_datetime=start_datetime,
        end_datetime=end_datetime
    )

    try:
        db.session.add(examination)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception(
            "API examination creation failed."
        )
        return jsonify({
            "success": False,
            "message": "Unable to create examination."
        }), 500

    return jsonify({
        "success": True,
        "message": "Examination created successfully.",
        "examination": {
            "id": examination.id,
            "title": examination.title,
            "course_id": examination.course_id,
            "duration_minutes": examination.duration_minutes,
            "total_marks": examination.total_marks,
            "start_datetime": (
                examination.start_datetime.isoformat()
                if examination.start_datetime else None
            ),
            "end_datetime": (
                examination.end_datetime.isoformat()
                if examination.end_datetime else None
            )
        }
    }), 201


# -------------------------------
# API 2: Student Listing
# -------------------------------

@auth_bp.route("/api/students", methods=["GET"])
def api_students():
    access_error = api_admin_required()
    if access_error:
        return access_error

    students = User.query.filter_by(role="Student").all()

    result = [
        {
            "id": student.id,
            "name": student.name,
            "email": student.email,
            "is_active": student.is_active
        }
        for student in students
    ]

    return jsonify({
        "success": True,
        "count": len(result),
        "students": result
    }), 200


# -------------------------------
# API 3: Examiner Listing
# -------------------------------

@auth_bp.route("/api/examiners", methods=["GET"])
def api_examiners():
    access_error = api_admin_required()
    if access_error:
        return access_error

    examiners = User.query.filter_by(role="Examiner").all()

    result = [
        {
            "id": examiner.id,
            "name": examiner.name,
            "email": examiner.email,
            "is_approved": examiner.is_approved,
            "is_active": examiner.is_active
        }
        for examiner in examiners
    ]

    return jsonify({
        "success": True,
        "count": len(result),
        "examiners": result
    }), 200


# -------------------------------
# API 4: Examination Slot Listing
# -------------------------------

@auth_bp.route("/api/slots", methods=["GET"])
def api_slots():
    access_error = api_admin_required()
    if access_error:
        return access_error

    slots = ExaminationSlot.query.all()

    result = []

    for slot in slots:
        result.append({
            "id": slot.id,
            "examination_id": slot.examination_id,
            "examination_title": (
                slot.examination.title
                if slot.examination else None
            ),
            "examiner_id": slot.examiner_id,
            "examiner_name": (
                slot.examiner.name
                if slot.examiner else None
            ),
            "slot_date": (
                slot.slot_date.isoformat()
                if slot.slot_date else None
            ),
            "start_time": (
                slot.start_time.isoformat()
                if slot.start_time else None
            ),
            "end_time": (
                slot.end_time.isoformat()
                if slot.end_time else None
            ),
            "capacity": slot.capacity,
            "is_active": slot.is_active
        })

    return jsonify({
        "success": True,
        "count": len(result),
        "slots": result
    }), 200


# -------------------------------
# API 5: Booking Listing
# -------------------------------

@auth_bp.route("/api/bookings", methods=["GET"])
def api_bookings():
    from app.models import Booking

    access_error = api_admin_required()
    if access_error:
        return access_error

    bookings = Booking.query.all()
    result = []

    for booking in bookings:
        result.append({
            "id": booking.id,
            "student_id": booking.student_id,
            "student_name": (
                booking.student.name if booking.student else None
            ),
            "slot_id": booking.slot_id,
            "examination_title": (
                booking.slot.examination.title
                if booking.slot and booking.slot.examination
                else None
            ),
            "slot_date": (
                booking.slot.slot_date.isoformat()
                if booking.slot and booking.slot.slot_date
                else None
            ),
            "start_time": (
                booking.slot.start_time.isoformat()
                if booking.slot and booking.slot.start_time
                else None
            ),
            "status": booking.status,
            "marks_obtained": booking.marks_obtained,
            "feedback": booking.feedback
        })

    return jsonify({
        "success": True,
        "count": len(result),
        "bookings": result
    }), 200
