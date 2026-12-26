from datetime import datetime, timedelta, timezone

import jwt
from flask import Blueprint, current_app, jsonify, request
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from ..extensions import db
from ..models import User


auth_bp = Blueprint("auth", __name__, url_prefix="/api")


def _error(code, message, status):
    return jsonify(error={"code": code, "message": message}), status


@auth_bp.post("/register")
def register():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _error("VALIDATION_ERROR", "Request body must be a JSON object.", 400)

    email = data.get("email")
    password = data.get("password")
    if not isinstance(email, str):
        return _error("VALIDATION_ERROR", "Email must be a string.", 400)

    email = email.strip().lower()
    if not email or len(email) > 254:
        return _error(
            "VALIDATION_ERROR", "Email must contain between 1 and 254 characters.", 400
        )
    if not isinstance(password, str) or not password:
        return _error("VALIDATION_ERROR", "Password must be a non-empty string.", 400)

    existing_user = db.session.execute(
        db.select(User).filter_by(email=email)
    ).scalar_one_or_none()
    if existing_user is not None:
        return _error("EMAIL_ALREADY_EXISTS", "Email is already registered.", 409)

    user = User(email=email, password_hash=generate_password_hash(password))
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        # Another request may have registered this email after our initial check.
        existing_user = db.session.execute(
            db.select(User).filter_by(email=email)
        ).scalar_one_or_none()
        if existing_user is not None:
            return _error("EMAIL_ALREADY_EXISTS", "Email is already registered.", 409)
        raise

    return jsonify(id=user.id, email=user.email), 201


@auth_bp.post("/login")
def login():
    """Issue a JWT for valid credentials, or return validation/credential errors."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _error("VALIDATION_ERROR", "Request body must be a JSON object.", 400)

    email = data.get("email")
    password = data.get("password")
    if not isinstance(email, str):
        return _error("VALIDATION_ERROR", "Email must be a string.", 400)

    email = email.strip().lower()
    if not email or len(email) > 254:
        return _error(
            "VALIDATION_ERROR", "Email must contain between 1 and 254 characters.", 400
        )
    if not isinstance(password, str) or not password:
        return _error("VALIDATION_ERROR", "Password must be a non-empty string.", 400)

    user = db.session.execute(
        db.select(User).filter_by(email=email)
    ).scalar_one_or_none()
    if user is None or not user.check_password(password):
        return _error("INVALID_CREDENTIALS", "Invalid email or password", 401)

    secret = current_app.config["JWT_SECRET"]
    lifetime = current_app.config["JWT_ACCESS_TOKEN_LIFETIME_SECONDS"]
    exp = datetime.now(timezone.utc) + timedelta(seconds=lifetime)
    payload = {"sub": str(user.id), "role": "user", "exp": exp}
    token = jwt.encode(payload, secret, algorithm="HS256")

    return jsonify(access_token=token), 200
