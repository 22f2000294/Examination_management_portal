
from flask import Flask

from config import Config
from app.extensions import db, login_manager, csrf
from app.models import User


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Register authentication routes
    from app.routes.auth import auth_bp
    app.register_blueprint(auth_bp)

    # Load models and create database tables
    from app import models

    with app.app_context():
        db.create_all()

    @app.route("/")
    def home():
        from flask import get_flashed_messages

        messages = get_flashed_messages()
        message_text = "".join(
            f"<p>{message}</p>" for message in messages
        )

        return message_text + "Examination Management Portal is running!"

    return app
