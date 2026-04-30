from flask import Blueprint, jsonify, request

from app.auth import require_auth
from app.user_service import (
    current_user_payload,
    current_user_avatar_response,
    add_current_user_wishlist_item,
    get_current_user_wishlist,
    get_user_collections,
    login_user as login_user_workflow,
    logout_user as logout_user_workflow,
    refresh_tokens as refresh_tokens_workflow,
    register_user as register_user_workflow,
    remove_current_user_wishlist_item,
    remove_from_collection,
    update_current_user,
    update_current_user_avatar,
    update_current_user_email,
    update_current_user_password,
    set_collection_status,
)

users_bp = Blueprint("users", __name__, url_prefix="/users")
auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@users_bp.post("/register")
def register_user():
    payload = request.get_json(silent=True) or {}
    response, error = register_user_workflow(payload)
    if error:
        return error
    return response


@users_bp.post("/login")
def login_user():
    payload = request.get_json(silent=True) or {}
    response, error = login_user_workflow(payload)
    if error:
        return error
    return response


@users_bp.get("/me")
@require_auth
def current_user():
    return jsonify(current_user_payload()), 200


@users_bp.patch("/me")
@require_auth
def update_user_profile():
    payload = request.get_json(silent=True) or {}
    updated_user, error = update_current_user(payload)
    if error:
        return error
    return jsonify(updated_user), 200


@users_bp.patch("/me/avatar")
@require_auth
def update_user_avatar():
    updated_user, error = update_current_user_avatar(
        request.files.get("avatar"))
    if error:
        return error
    return jsonify(updated_user), 200


@users_bp.get("/me/avatar")
@require_auth
def current_user_avatar():
    response, error = current_user_avatar_response()
    if error:
        return error
    return response


@users_bp.patch("/me/password")
@require_auth
def update_user_password():
    payload = request.get_json(silent=True) or {}
    response_payload, error = update_current_user_password(payload)
    if error:
        return error
    return jsonify(response_payload), 200


@users_bp.patch("/me/email")
@require_auth
def update_user_email():
    payload = request.get_json(silent=True) or {}
    updated_user, error = update_current_user_email(payload)
    if error:
        return error
    return jsonify(updated_user), 200


@users_bp.get("/me/wishlist")
@require_auth
def current_user_wishlist():
    wishlist, error = get_current_user_wishlist()
    if error:
        return error
    return jsonify(wishlist), 200


@users_bp.post("/me/wishlist")
@require_auth
def add_user_wishlist_item():
    payload = request.get_json(silent=True) or {}
    game, error = add_current_user_wishlist_item(payload)
    if error:
        return error
    return jsonify(game), 200


@users_bp.delete("/me/wishlist/<int:game_id>")
@require_auth
def remove_user_wishlist_item(game_id: int):
    response_payload, error = remove_current_user_wishlist_item(game_id)
    if error:
        return error
    return jsonify(response_payload), 200


@users_bp.post("/echo")
@require_auth
def users_echo():
    return jsonify({"status": "ok"}), 200


@auth_bp.post("/refresh")
def refresh_tokens():
    raw_refresh = request.cookies.get("refresh_token")
    response, error = refresh_tokens_workflow(raw_refresh)
    if error:
        return error
    return response


@auth_bp.post("/logout")
def logout_user():
    raw_refresh = request.cookies.get("refresh_token")
    return logout_user_workflow(raw_refresh)


"""COLLECTION ROUTES - Handles user game collection management (playing, completed, not played)"""


@users_bp.post("/me/collections")
@require_auth
def list_collections():
    return jsonify(get_user_collections()), 200


@users_bp.put("/me/collections/<int:game_id>")
@require_auth
def update_collection(game_id: int):
    payload = request.get_json(silent=True) or {}
    status = payload.get("status")

    collection_item = set_collection_status(game_id, status)
    return jsonify(collection_item), 200


@users_bp.delete("/me/collections/<int:game_id>")
@require_auth
def delete_collection(game_id: int):
    # user_id = int(get_jwt_identity())
    remove_from_collection(game_id)
    return "", 204
