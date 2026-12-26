from functools import wraps

import jwt
from flask import current_app, g, jsonify, request


def require_auth(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        secret = current_app.config["JWT_SECRET"]
        try:
            scheme, token = request.headers.get("Authorization", "").split()
            if scheme.lower() != "bearer":
                raise ValueError("Expected Bearer authorization")

            payload = jwt.decode(
                token,
                secret,
                algorithms=["HS256"],
                options={"require": ["sub", "exp"]},
            )
            user_id = int(payload["sub"])
        except jwt.ExpiredSignatureError:
            return jsonify(error={
                "code": "UNAUTHORIZED",
                "message": "Token has expired",
            }), 401
        except (jwt.InvalidTokenError, ValueError, TypeError):
            return jsonify(error={
                "code": "UNAUTHORIZED",
                "message": "A valid bearer token is required",
            }), 401

        g.current_user_id = user_id
        return view(*args, **kwargs)

    return wrapped
