from flask import Blueprint, g, jsonify, request
from sqlalchemy.exc import IntegrityError

from ..auth.decorators import require_auth
from ..extensions import db
from ..models import User

main_bp = Blueprint("main", __name__, url_prefix="/api")


def _error(code, message, status):
	return jsonify(error={"code": code, "message": message}), status


def _profile(user):
	return jsonify({
		"id": user.id,
		"email": user.email,
		"created_at": user.created_at.isoformat(),
	})


@main_bp.get("/ping")
def ping():
	return jsonify(message="pong")

@main_bp.get("/health")
def health():
	return jsonify(status="200", message="healthy")


@main_bp.get("/admin/ping")
@require_auth
def admin_ping():
	user = db.session.get(User, g.current_user_id)
	if user is None or user.role != "admin":
		return _error("FORBIDDEN", "Admin access required", 403)
	return jsonify(message="pong"), 200


@main_bp.get("/me")
@require_auth
def me():
	user = db.session.get(User, g.current_user_id)
	if user is None:
		return _error("USER_NOT_FOUND", "User not found", 404)

	return _profile(user)


@main_bp.patch("/me")
@require_auth
def update_me():
	data = request.get_json(silent=True)
	if not isinstance(data, dict):
		return _error("VALIDATION_ERROR", "Request body must be a JSON object.", 400)
	if set(data) != {"email"}:
		return _error("VALIDATION_ERROR", "Only the email field is allowed and required.", 400)

	email = data["email"]
	if not isinstance(email, str):
		return _error("VALIDATION_ERROR", "Email must be a string.", 400)
	email = email.strip().lower()
	if not email or len(email) > 254:
		return _error(
			"VALIDATION_ERROR", "Email must contain between 1 and 254 characters.", 400
		)

	user_id = g.current_user_id
	conflict_query = db.select(User).where(User.email == email, User.id != user_id)
	if db.session.execute(conflict_query).scalar_one_or_none() is not None:
		return _error("EMAIL_ALREADY_EXISTS", "Email is already registered.", 409)

	user = db.session.get(User, user_id)
	if user is None:
		return _error("USER_NOT_FOUND", "User not found", 404)

	user.email = email
	try:
		db.session.commit()
	except IntegrityError:
		db.session.rollback()
		# Handle an email claimed by another request after the initial check.
		if db.session.execute(conflict_query).scalar_one_or_none() is not None:
			return _error("EMAIL_ALREADY_EXISTS", "Email is already registered.", 409)
		raise

	return _profile(user), 200
