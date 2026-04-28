from collections.abc import Callable
from functools import wraps
from typing import Any

import jwt
from flask import current_app, g, jsonify, request


def _read_access_token() -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header.removeprefix("Bearer ").strip()
    return request.cookies.get("access_token")


def decode_access_token() -> tuple[dict[str, Any] | None, tuple[Any, int] | None]:
    token = _read_access_token()
    if not token:
        return None, (jsonify({"detail": "Missing or invalid Authorization header"}), 401)

    try:
        payload = jwt.decode(
            token,
            current_app.config["JWT_SECRET_KEY"],
            algorithms=[current_app.config["JWT_ALGORITHM"]],
        )
    except jwt.ExpiredSignatureError:
        return None, (jsonify({"detail": "Access token expired"}), 401)
    except jwt.InvalidTokenError:
        return None, (jsonify({"detail": "Invalid token"}), 401)

    return payload, None


def require_auth(func: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any):
        payload, error_response = decode_access_token()
        if error_response:
            return error_response
        g.jwt_payload = payload
        return func(*args, **kwargs)

    return wrapper
