import os

from dotenv import load_dotenv
from flask import Flask

load_dotenv()


def create_app(config_name=None):
    from .extensions import db, migrate
    from .config import config_by_name

    config_name = config_name or os.environ.get("APP_ENV", "development")
    config_class = config_by_name.get(config_name)
    if config_class is None:
        raise ValueError(f"Unknown app environment: {config_name}")
    if config_name == "production" and not config_class.SQLALCHEMY_DATABASE_URI:
        raise ValueError("DATABASE_URL must be set for the production configuration")

    app = Flask(__name__)
    app.config["CONFIG_NAME"] = config_name
    app.config.from_object(config_class)
    db.init_app(app)

    from . import models  # Register models for database migrations.

    migrate.init_app(app, db)

    from .cli import promote_admin
    app.cli.add_command(promote_admin)

    from .main import main_bp
    app.register_blueprint(main_bp)

    from .auth import auth_bp
    app.register_blueprint(auth_bp)

    if config_name == "development":
        print(f"Loaded config: ENV_NAME={app.config['ENV_NAME']}", flush=True)
        print(f"JWT_SECRET is set: {bool(app.config['JWT_SECRET'])}")
        print(f"DATABASE_URL is set: {bool(app.config['SQLALCHEMY_DATABASE_URI'])}")

    return app
