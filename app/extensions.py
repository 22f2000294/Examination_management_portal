
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect


# Database extension
db = SQLAlchemy()


# Authentication and session management
login_manager = LoginManager()
login_manager.login_view = "auth.login"


# Cross-Site Request Forgery protection
csrf = CSRFProtect()
