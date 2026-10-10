
from getpass import getpass
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import User


app = create_app()

with app.app_context():
    admin_email = input("Enter Admin email: ").strip().lower()

    existing_admin = User.query.filter_by(email=admin_email).first()

    if existing_admin:
        print("A user with this email already exists.")
    else:
        admin_name = input("Enter Admin name: ").strip()
        admin_password = getpass("Enter Admin password: ")

        if not admin_name or not admin_email or not admin_password:
            print("Name, email, and password are required.")
        else:
            admin = User(
                name=admin_name,
                email=admin_email,
                password_hash=generate_password_hash(admin_password),
                role="Admin",
                is_approved=True
            )

            db.session.add(admin)
            db.session.commit()

            print("Admin account created successfully!")
