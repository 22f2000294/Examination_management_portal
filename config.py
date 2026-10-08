import os


class Config:
    SECRET_KEY = os.environ.get(
        "SECRET_KEY",
        "examination-portal-development-key"
    )

    SQLALCHEMY_DATABASE_URI = "sqlite:///examination.db"

    SQLALCHEMY_TRACK_MODIFICATIONS = False