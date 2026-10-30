from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from app.extensions import db


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)

    password_hash = db.Column(db.String(255), nullable=False)

    role = db.Column(db.String(20), nullable=False)
    is_approved = db.Column(db.Boolean, default=False, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    __table_args__ = (
        db.CheckConstraint(
            "role IN ('Admin', 'Examiner', 'Student')",
            name="check_valid_user_role"
        ),
    )

    # Hash and store the user's password
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    # Verify the entered password
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Course(db.Model):
    __tablename__ = "courses"

    id = db.Column(db.Integer, primary_key=True)
    course_name = db.Column(db.String(150), nullable=False)
    course_code = db.Column(db.String(30), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)


class ExaminerProfile(db.Model):
    __tablename__ = "examiner_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        unique=True,
        nullable=False
    )

    department = db.Column(db.String(100), nullable=True)
    qualification = db.Column(db.String(150), nullable=True)
    specialization = db.Column(db.String(150), nullable=True)

    user = db.relationship("User", backref="examiner_profile")


class ExaminationRubric(db.Model):
    __tablename__ = "examination_rubrics"

    id = db.Column(db.Integer, primary_key=True)
    examination_id = db.Column(
        db.Integer,
        db.ForeignKey("examinations.id"),
        nullable=False
    )

    criterion = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=True)
    maximum_marks = db.Column(db.Integer, nullable=False)

    examination = db.relationship("Examination", backref="rubrics")
    __table_args__ = (
        db.CheckConstraint(
            "maximum_marks > 0",
            name="check_positive_rubric_marks"
        ),
    )


from datetime import datetime

class Examination(db.Model):
    __tablename__ = "examinations"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=True)

    course_id = db.Column(
        db.Integer,
        db.ForeignKey("courses.id"),
        nullable=False
    )

    duration_minutes = db.Column(db.Integer, nullable=False)
    total_marks = db.Column(db.Integer, nullable=False)

    start_datetime = db.Column(db.DateTime, nullable=True)
    end_datetime = db.Column(db.DateTime, nullable=True)

    is_active = db.Column(db.Boolean, default=True, nullable=False)
    
    slot_creation_open = db.Column(
        db.Boolean,
        default=True,
        nullable=False
    )

    booking_open = db.Column(
        db.Boolean,
        default=True,
        nullable=False
    )


    course = db.relationship("Course", backref="examinations")

    __table_args__ = (
        db.CheckConstraint(
            "duration_minutes > 0",
            name="check_positive_duration"
        ),
        db.CheckConstraint(
            "total_marks > 0",
            name="check_positive_total_marks"
        ),
    )



class ExaminationSlot(db.Model):
    __tablename__ = "examination_slots"

    id = db.Column(db.Integer, primary_key=True)

    examination_id = db.Column(
        db.Integer,
        db.ForeignKey("examinations.id"),
        nullable=False
    )

    examiner_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    slot_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    capacity = db.Column(db.Integer, nullable=False, default=1)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    examination = db.relationship("Examination", backref="slots")
    examiner = db.relationship("User", backref="assigned_slots")

    __table_args__ = (
        db.CheckConstraint(
            "capacity > 0",
            name="check_positive_capacity"
        ),
        db.CheckConstraint(
            "end_time > start_time",
            name="check_valid_slot_time"
        ),
    )



class Booking(db.Model):
    __tablename__ = "bookings"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )
    slot_id = db.Column(
        db.Integer,
        db.ForeignKey("examination_slots.id"),
        nullable=False
    )

    booking_date = db.Column(
        db.DateTime,
        nullable=False,
        default=db.func.current_timestamp()
    )
    status = db.Column(db.String(20), nullable=False, default="Booked")
    marks_obtained = db.Column(db.Float, nullable=True)
    feedback = db.Column(db.Text, nullable=True)

    student = db.relationship(
        "User",
        foreign_keys=[student_id],
        backref="bookings"
    )
    slot = db.relationship("ExaminationSlot", backref="bookings")

    __table_args__ = (
        db.UniqueConstraint(
            "student_id",
            "slot_id",
            name="unique_student_slot_booking"
        ),
        db.CheckConstraint(
            "status IN ('Booked', 'Completed', 'Cancelled')",
            name="check_booking_status"
        ),
    )

    
class BookingRubricScore(db.Model):
    __tablename__ = "booking_rubric_scores"

    id = db.Column(db.Integer, primary_key=True)

    booking_id = db.Column(
        db.Integer,
        db.ForeignKey("bookings.id"),
        nullable=False
    )

    rubric_id = db.Column(
        db.Integer,
        db.ForeignKey("examination_rubrics.id"),
        nullable=False
    )

    marks_awarded = db.Column(db.Float, nullable=False)

    booking = db.relationship(
        "Booking",
        backref=db.backref("rubric_scores", cascade="all, delete-orphan")
    )

    rubric = db.relationship("ExaminationRubric")

    __table_args__ = (
        db.UniqueConstraint(
            "booking_id",
            "rubric_id",
            name="unique_booking_rubric_score"
        ),
        db.CheckConstraint(
            "marks_awarded >= 0",
            name="check_nonnegative_rubric_score"
        ),
    )

