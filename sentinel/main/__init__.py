from flask import Blueprint, jsonify

main_bp = Blueprint("main", __name__, url_prefix="/api")


@main_bp.get("/ping")
def ping():
	return jsonify(message="pong")

@main_bp.get("/health")
def health():
	return jsonify(status="200", message="healthy")
