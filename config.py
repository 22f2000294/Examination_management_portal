import os


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")

    if not SECRET_KEY:
        raise RuntimeError(
            "SECRET_KEY environment variable is not set. "
            "Please configure it before starting the application."
        )

    _db_url = os.environ.get("DATABASE_URL")
    if _db_url:
        # Neon Postgres — psycopg (v3) driver ke saath
        if _db_url.startswith("postgres://"):
            _db_url = "postgresql+psycopg://" + _db_url[len("postgres://"):]
        elif _db_url.startswith("postgresql://"):
            _db_url = "postgresql+psycopg://" + _db_url[len("postgresql://"):]
        SQLALCHEMY_DATABASE_URI = _db_url
        
    elif os.environ.get("VERCEL"):
        # Vercel pe sirf /tmp me file ban sakti hai
        SQLALCHEMY_DATABASE_URI = "sqlite:////tmp/examination.db"
    else:
        # Local pe pehle jaisa hi chalega
        SQLALCHEMY_DATABASE_URI = "sqlite:///examination.db"

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    SESSION_COOKIE_SECURE = (
        os.environ.get("SESSION_COOKIE_SECURE", "False").lower()
        == "true"
    )