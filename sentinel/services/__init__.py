from urllib.parse import urlsplit

from flask import Blueprint, g, jsonify, request

from ..auth.decorators import require_auth
from ..extensions import db
from ..models import MonitoredService, User

services_bp = Blueprint("services", __name__, url_prefix="/api")


def _error(code, message, status):
	return jsonify(error={"code": code, "message": message}), status


def _validate_service(data):
    if not isinstance(data, dict):
        return None, "Request body must be a JSON object."
    if set(data) - {"name", "url", "id", "status", "created_at", "user_id"}:
        return None, "Unknown service fields."

    name = data.get("name")
    url = data.get("url")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 120:
        return None, "Name must contain between 1 and 120 characters."
    if not isinstance(url, str) or not 1 <= len(url.strip()) <= 2048:
        return None, "URL must contain between 1 and 2048 characters."

    url = url.strip()
    try:
        parsed = urlsplit(url)
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname
                or any(character.isspace() or ord(character) < 32 for character in url)):
            raise ValueError()
        parsed.port  # Reject malformed port numbers.
    except ValueError:
        return None, "URL must be an absolute HTTP or HTTPS URL with a hostname."

    return {"name": name.strip(), "url": url}, None


@services_bp.get("/services")
@require_auth
def list_services():
    try:
        page = int(request.args.get("page", "1"))
        per_page = int(request.args.get("per_page", "20"))
        if page < 1 or not 1 <= per_page <= 50:
            raise ValueError()
    except ValueError:
        return _error(
            "VALIDATION_ERROR",
            "page must be an integer >= 1; per_page must be an integer between 1 and 50.",
            400,
        )

    if db.session.get(User, g.current_user_id) is None:
        return _error("USER_NOT_FOUND", "User not found", 404)

    query = (
        db.select(MonitoredService)
        .where(MonitoredService.user_id == g.current_user_id)
        .order_by(MonitoredService.id.asc())
    )
    pagination = db.paginate(query, page=page, per_page=per_page, error_out=False)
    return jsonify(page=page, per_page=per_page, total=pagination.total,
                   pages=pagination.pages, items=[
        {
            "id": service.id,
            "name": service.name,
            "url": service.url,
            "status": service.status,
            "created_at": service.created_at.isoformat(),
            "user_id": service.user_id,
        }
        for service in pagination.items
    ]), 200


@services_bp.post("/services")
@require_auth
def create_service():
    fields, error = _validate_service(request.get_json(silent=True))
    if error:
        return _error("VALIDATION_ERROR", error, 400)
    if db.session.get(User, g.current_user_id) is None:
        return _error("USER_NOT_FOUND", "User not found", 404)

    service = MonitoredService(
        name=fields["name"], url=fields["url"], user_id=g.current_user_id
    )
    db.session.add(service)
    db.session.commit()
    return jsonify(
        id=service.id,
        name=service.name,
        url=service.url,
        status=service.status,
        created_at=service.created_at.isoformat(),
        user_id=service.user_id,
    ), 201


def _owned_service(service_id):
    if db.session.get(User, g.current_user_id) is None:
        return None, _error("USER_NOT_FOUND", "User not found", 404)
    service = db.session.get(MonitoredService, service_id)
    if service is None:
        return None, _error("SERVICE_NOT_FOUND", "Service not found", 404)
    if service.user_id != g.current_user_id:
        return None, _error("FORBIDDEN", "You do not own this service", 403)
    return service, None


@services_bp.get("/services/<int:service_id>")
@require_auth
def get_service(service_id):
    service, error = _owned_service(service_id)
    if error is not None:
        return error
    return jsonify(
        id=service.id, name=service.name, url=service.url, status=service.status,
        created_at=service.created_at.isoformat(), user_id=service.user_id,
    ), 200


@services_bp.patch("/services/<int:service_id>")
@require_auth
def update_service(service_id):
    service, error = _owned_service(service_id)
    if error is not None:
        return error
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data or set(data) - {"name", "url"}:
        return _error("VALIDATION_ERROR", "Provide name and/or url only.", 400)
    fields, error = _validate_service({
        "name": data.get("name", service.name),
        "url": data.get("url", service.url),
    })
    if error:
        return _error("VALIDATION_ERROR", error, 400)
    service.name = fields["name"]
    service.url = fields["url"]
    db.session.commit()
    return jsonify(
        id=service.id, name=service.name, url=service.url, status=service.status,
        created_at=service.created_at.isoformat(), user_id=service.user_id,
    ), 200


@services_bp.delete("/services/<int:service_id>")
@require_auth
def delete_service(service_id):
    service, error = _owned_service(service_id)
    if error is not None:
        return error
    db.session.delete(service)
    db.session.commit()
    return "", 204


