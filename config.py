
import os


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")

    if not SECRET_KEY:
        raise RuntimeError(
            "SECRET_KEY environment variable is not set. "
            "Please configure it before starting the application."
        )

    SQLALCHEMY_DATABASE_URI = "sqlite:///examination.db"

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Session cookie security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    

    # Enable HTTPS-only cookies in production.
    # Keep False when running locally over HTTP.
    SESSION_COOKIE_SECURE = (
        os.environ.get("SESSION_COOKIE_SECURE", "False").lower()
        == "true"
    )
