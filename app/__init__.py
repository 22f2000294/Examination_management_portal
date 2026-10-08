from flask import Flask

from config import Config
from app.extensions import db, login_manager


def create_app():
    app = Flask(__name__)

    app.config.from_object(Config)

    db.init_app(app)
    login_manager.init_app(app)

    @app.route("/")
    def home():
        return "Examination Management Portal is running!"

    return app