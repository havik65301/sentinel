from flask import Blueprint

main_bp = Blueprint("main", __name__, url_prefix="/api")


@main_bp.get("/ping")
def ping():
	return "pong"

