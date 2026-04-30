import json

from datetime import UTC, date, datetime
from io import BytesIO

from flask import current_app, g, jsonify, make_response, send_file
from app.models import UserCollectionGame

from app.extensions import db_session
from app.auth_services import (
    create_access_token,
    create_refresh_token,
    create_user,
    hash_password,
    revoke_refresh_token,
    rotate_refresh_token,
    verify_password,
)
from app.image_service import resize_image_half
from app.models import RawgGame, User, WishlistItem


def register_user(payload: dict):
    required_fields = ["firstname", "lastname",
                       "password", "email", "date_of_birth"]
    missing = [field for field in required_fields if field not in payload]
    if missing:
        return None, (jsonify({"detail": f"Missing required fields: {', '.join(missing)}"}), 400)

    try:
        dob = date.fromisoformat(payload["date_of_birth"])
    except ValueError:
        return None, (jsonify({"detail": "date_of_birth must be YYYY-MM-DD"}), 400)

    if User.query.filter_by(email=payload["email"]).first():
        return None, (jsonify({"detail": "Email already registered"}), 409)

    user = create_user(
        firstname=payload["firstname"],
        lastname=payload["lastname"],
        email=payload["email"],
        password=payload["password"],
        date_of_birth=dob,
    )
    access_token = create_access_token(user)
    refresh_token = create_refresh_token(user)

    response = make_response(
        jsonify(
            {
                "id": user.id,
                "firstname": user.firstname,
                "lastname": user.lastname,
                "email": user.email,
                "date_of_birth": user.date_of_birth.isoformat(),
                "access_token": access_token,
                "token_type": "bearer",
            }
        ),
        201,
    )
    set_auth_cookies(response, access_token, refresh_token)
    return response, None


def login_user(payload: dict):
    email = payload.get("email")
    password = payload.get("password")
    if not email or not password:
        return None, (jsonify({"detail": "Missing required fields: email, password"}), 400)

    user = User.query.filter_by(email=email).first()
    if user is None or not verify_password(password, user.encrypted_password):
        return None, (jsonify({"detail": "Invalid email or password"}), 401)

    access_token = create_access_token(user)
    refresh_token = create_refresh_token(user)
    response = make_response(
        jsonify(
            {
                "message": "Login successful",
                "access_token": access_token,
                "token_type": "bearer",
            }
        ),
        200,
    )
    set_auth_cookies(response, access_token, refresh_token)
    return response, None


def current_user_payload():
    payload = g.jwt_payload
    user = db_session.get(User, payload.get("sub"))

    if user is None:
        return {
            "id": payload.get("sub"),
            "email": payload.get("email"),
            "firstname": payload.get("firstname"),
            "lastname": payload.get("lastname"),
            "date_of_birth": None,
            "biography": None,
        }

    return user_payload(user)


def user_payload(user: User):
    return {
        "id": str(user.id),
        "email": user.email,
        "firstname": user.firstname,
        "lastname": user.lastname,
        "date_of_birth": user.date_of_birth.isoformat(),
        "biography": user.biography or "",
        "avatar_updated_at": (
            user.avatar_updated_at.isoformat() if user.avatar_updated_at else None
        ),
    }


def current_user():
    token_payload = g.jwt_payload
    return db_session.get(User, token_payload.get("sub"))


def update_current_user(payload: dict):
    allowed_fields = {"firstname", "lastname", "date_of_birth", "biography"}
    unknown_fields = sorted(set(payload) - allowed_fields)
    if unknown_fields:
        return None, (
            jsonify({"detail": f"Unsupported fields: {', '.join(unknown_fields)}"}),
            400,
        )

    user = current_user()
    if user is None:
        return None, (jsonify({"detail": "User not found"}), 404)

    if "firstname" in payload:
        firstname = str(payload["firstname"]).strip()
        if not firstname:
            return None, (jsonify({"detail": "firstname cannot be empty"}), 400)
        user.firstname = firstname

    if "lastname" in payload:
        lastname = str(payload["lastname"]).strip()
        if not lastname:
            return None, (jsonify({"detail": "lastname cannot be empty"}), 400)
        user.lastname = lastname

    if "date_of_birth" in payload:
        try:
            user.date_of_birth = date.fromisoformat(payload["date_of_birth"])
        except (TypeError, ValueError):
            return None, (jsonify({"detail": "date_of_birth must be YYYY-MM-DD"}), 400)

    if "biography" in payload:
        user.biography = str(payload["biography"]).strip() or None

    db_session.commit()
    return user_payload(user), None


def update_current_user_avatar(uploaded_file):
    user = current_user()
    if user is None:
        return None, (jsonify({"detail": "User not found"}), 404)

    if uploaded_file is None:
        return None, (jsonify({"detail": "Avatar file is required"}), 400)

    image_bytes = uploaded_file.read()
    if not image_bytes:
        return None, (jsonify({"detail": "Avatar file cannot be empty"}), 400)

    try:
        resized_bytes, resized_mime_type = resize_image_half(
            image_bytes,
            uploaded_file.mimetype,
        )
    except ValueError as exc:
        return None, (jsonify({"detail": str(exc)}), 400)

    user.avatar_blob = resized_bytes
    user.avatar_mime_type = resized_mime_type
    user.avatar_updated_at = datetime.now(UTC)
    db_session.commit()

    return user_payload(user), None


def update_current_user_password(payload: dict):
    allowed_fields = {"current_password", "new_password"}
    unknown_fields = sorted(set(payload) - allowed_fields)
    if unknown_fields:
        return None, (
            jsonify({"detail": f"Unsupported fields: {', '.join(unknown_fields)}"}),
            400,
        )

    current_password = payload.get("current_password")
    new_password = payload.get("new_password")
    if not current_password or not new_password:
        return None, (
            jsonify(
                {
                    "detail": (
                        "Missing required fields: current_password, new_password"
                    )
                }
            ),
            400,
        )

    if not isinstance(current_password, str) or not isinstance(new_password, str):
        return None, (
            jsonify({"detail": "current_password and new_password must be strings"}),
            400,
        )

    user = current_user()
    if user is None:
        return None, (jsonify({"detail": "User not found"}), 404)

    if not verify_password(current_password, user.encrypted_password):
        return None, (jsonify({"detail": "Current password is incorrect"}), 401)

    if len(new_password) < 8:
        return None, (
            jsonify({"detail": "new_password must be at least 8 characters"}),
            400,
        )

    if current_password == new_password:
        return None, (
            jsonify(
                {"detail": "new_password must be different from current_password"}),
            400,
        )

    user.encrypted_password = hash_password(new_password)
    db_session.commit()

    return {"message": "Password updated"}, None


def update_current_user_email(payload: dict):
    allowed_fields = {"current_email", "new_email", "password"}
    unknown_fields = sorted(set(payload) - allowed_fields)
    if unknown_fields:
        return None, (
            jsonify({"detail": f"Unsupported fields: {', '.join(unknown_fields)}"}),
            400,
        )

    current_email = payload.get("current_email")
    new_email = payload.get("new_email")
    password = payload.get("password")
    if not current_email or not new_email or not password:
        return None, (
            jsonify(
                {
                    "detail": (
                        "Missing required fields: current_email, new_email, password"
                    )
                }
            ),
            400,
        )

    if (
        not isinstance(current_email, str)
        or not isinstance(new_email, str)
        or not isinstance(password, str)
    ):
        return None, (
            jsonify(
                {"detail": "current_email, new_email, and password must be strings"}),
            400,
        )

    user = current_user()
    if user is None:
        return None, (jsonify({"detail": "User not found"}), 404)

    normalized_current_email = current_email.strip().lower()
    normalized_new_email = new_email.strip().lower()

    if user.email.lower() != normalized_current_email:
        return None, (jsonify({"detail": "Current email does not match"}), 400)

    if "@" not in normalized_new_email or "." not in normalized_new_email:
        return None, (jsonify({"detail": "new_email must be a valid email address"}), 400)

    if user.email.lower() == normalized_new_email:
        return None, (
            jsonify({"detail": "new_email must be different from current_email"}),
            400,
        )

    if not verify_password(password, user.encrypted_password):
        return None, (jsonify({"detail": "Password is incorrect"}), 401)

    existing_user = User.query.filter_by(email=normalized_new_email).first()
    if existing_user is not None and existing_user.id != user.id:
        return None, (jsonify({"detail": "Email already registered"}), 409)

    user.email = normalized_new_email
    db_session.commit()

    return user_payload(user), None


def current_user_avatar_response():
    user = current_user()
    if user is None:
        return None, (jsonify({"detail": "User not found"}), 404)

    if not user.avatar_blob or not user.avatar_mime_type:
        return None, (jsonify({"detail": "Avatar not found"}), 404)

    return send_file(
        BytesIO(user.avatar_blob),
        mimetype=user.avatar_mime_type,
        max_age=3600,
    ), None


def get_current_user_wishlist():
    user = current_user()
    if user is None:
        return None, (jsonify({"detail": "User not found"}), 404)

    wishlist_items = (
        WishlistItem.query
        .filter_by(user_id=user.id)
        .order_by(WishlistItem.created_at.desc())
        .all()
    )
    game_ids = [item.game_id for item in wishlist_items]
    if not game_ids:
        return [], None

    games = RawgGame.query.filter(RawgGame.rawg_id.in_(game_ids)).all()
    games_by_rawg_id = {game.rawg_id: game for game in games}

    return [
        json.loads(games_by_rawg_id[game_id].raw_json)
        for game_id in game_ids
        if game_id in games_by_rawg_id
    ], None


def add_current_user_wishlist_item(payload: dict):
    user = current_user()
    if user is None:
        return None, (jsonify({"detail": "User not found"}), 404)

    game_id = payload.get("game_id")
    if game_id is None:
        return None, (jsonify({"detail": "Missing required fields: game_id"}), 400)

    try:
        parsed_game_id = int(game_id)
    except (TypeError, ValueError):
        return None, (jsonify({"detail": "game_id must be a number"}), 400)

    game = RawgGame.query.filter_by(rawg_id=parsed_game_id).first()
    if game is None:
        return None, (jsonify({"detail": f"Game {parsed_game_id} not found"}), 404)

    existing = WishlistItem.query.filter_by(
        user_id=user.id,
        game_id=parsed_game_id,
    ).first()
    if existing is None:
        db_session.add(
            WishlistItem(
                user_id=user.id,
                game_id=parsed_game_id,
                created_at=datetime.now(UTC),
            )
        )
        db_session.commit()

    return json.loads(game.raw_json), None


def remove_current_user_wishlist_item(game_id: int):
    user = current_user()
    if user is None:
        return None, (jsonify({"detail": "User not found"}), 404)

    WishlistItem.query.filter_by(user_id=user.id, game_id=game_id).delete()
    db_session.commit()

    return {"message": "Wishlist item removed"}, None


def refresh_tokens(raw_refresh: str | None):
    if not raw_refresh:
        return None, (jsonify({"detail": "Missing refresh token"}), 401)

    try:
        _, new_access, new_refresh = rotate_refresh_token(raw_refresh)
    except ValueError as exc:
        return None, (jsonify({"detail": str(exc)}), 401)

    response = make_response(jsonify({"message": "Token refreshed"}), 200)
    set_auth_cookies(response, new_access, new_refresh)
    return response, None


def logout_user(raw_refresh: str | None):
    if raw_refresh:
        revoke_refresh_token(raw_refresh)

    response = make_response(jsonify({"message": "Logged out"}), 200)
    clear_auth_cookies(response)
    return response


def set_auth_cookies(response, access_token: str, refresh_token: str):
    cookie_kwargs = {
        "httponly": True,
        "samesite": current_app.config["AUTH_COOKIE_SAMESITE"],
        "secure": current_app.config["AUTH_COOKIE_SECURE"],
    }
    response.set_cookie("access_token", access_token, **cookie_kwargs)
    response.set_cookie("refresh_token", refresh_token, **cookie_kwargs)


def clear_auth_cookies(response):
    cookie_kwargs = {
        "samesite": current_app.config["AUTH_COOKIE_SAMESITE"],
        "secure": current_app.config["AUTH_COOKIE_SECURE"],
    }
    response.delete_cookie("access_token", **cookie_kwargs)
    response.delete_cookie("refresh_token", **cookie_kwargs)


"""COLLECTION SERVICE - Handles user game collection management (playing, completed, not played)"""

COLLECTION_STATUSES = {"playing", "completed", "not_played"}


def serialize_collection_item(item: UserCollectionGame):
    return {
        "game_id": item.game_id,
        "status": item.status,
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }


def get_user_collections():
    user = current_user()

    if user is None:
        return None, (jsonify({"detail": "User not found"}), 404)

    print(f"Fetching collection for user {user.id}")
    items = (
        UserCollectionGame.query
        .filter_by(user_id=user.id)
        .order_by(UserCollectionGame.updated_at.desc())
        .all()
    )
    return [serialize_collection_item(item) for item in items]


def set_collection_status(game_id: int, status: str):
    user = current_user()
    if status not in COLLECTION_STATUSES:
        raise ValueError("Invalid collection status")

    item = UserCollectionGame.query.filter_by(
        user_id=user.id,
        game_id=game_id,
    ).first()

    if item is None:
        item = UserCollectionGame(
            user_id=user.id,
            game_id=game_id,
            status=status,
        )
        db_session.add(item)
    else:
        item.status = status
        print(item.status)
    db_session.commit()
    return serialize_collection_item(item)


def remove_from_collection(game_id: int):
    user = current_user()
    item = UserCollectionGame.query.filter_by(
        user_id=user.id,
        game_id=game_id,
    ).first()
    if item is None:
        return
    db_session.delete(item)
    db_session.commit()
