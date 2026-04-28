from urllib.error import HTTPError, URLError

from flask import Blueprint, jsonify, request

from app.games_service import (
    get_games,
    get_genres,
    get_or_fetch_game_detail,
    refresh_games,
    refresh_genres,
    rollback,
    search_games,
)

games_bp = Blueprint("stellar", __name__, url_prefix="/stellar")


@games_bp.post("/game-refresh")
def game_refresh():
    target_count = int(request.args.get("target_count", "300"))
    page_size = request.args.get("page_size", "300")
    page = request.args.get("page")

    try:
        inserted_count = refresh_games(
            target_count=target_count, page_size=page_size, page=page)
    except ValueError as exc:
        rollback()
        return jsonify({"detail": str(exc)}), 500
    except HTTPError as exc:
        rollback()
        return jsonify({"detail": f"stellar-api request failed with status {exc.code}"}), 502
    except URLError as exc:
        rollback()
        return jsonify({"detail": f"stellar-api request failed: {exc.reason}"}), 502
    except TimeoutError:
        rollback()
        return jsonify({"detail": "stellar-api request timed out"}), 504

    return jsonify({"message": "stellar-api games refreshed", "inserted": inserted_count}), 200


@games_bp.post("/genre-refresh")
def genre_refresh():
    page_size = request.args.get("page_size")
    page = request.args.get("page")

    try:
        inserted_count = refresh_genres(page_size=page_size, page=page)
    except ValueError as exc:
        rollback()
        return jsonify({"detail": str(exc)}), 500
    except HTTPError as exc:
        rollback()
        return jsonify({"detail": f"stellar-api request failed with status {exc.code}"}), 502
    except URLError as exc:
        rollback()
        return jsonify({"detail": f"stellar-api request failed: {exc.reason}"}), 502
    except TimeoutError:
        rollback()
        return jsonify({"detail": "stellar-api request timed out"}), 504

    return jsonify({"message": "stellar-api genres refreshed", "inserted": inserted_count}), 200


@games_bp.get("/games")
def games():
    return jsonify(get_games()), 200


@games_bp.get("/games/search")
def game_search():
    query = request.args.get("q", "")
    limit = request.args.get("limit", "10")

    try:
        parsed_limit = int(limit)
    except ValueError:
        return jsonify({"detail": "limit must be a number"}), 400

    return jsonify(search_games(query, parsed_limit)), 200


@games_bp.get("/genres")
def genres():
    return jsonify(get_genres()), 200


@games_bp.get("/game_details/<int:game_id>")
def game_details(game_id: int):
    try:
        payload, _ = get_or_fetch_game_detail(game_id)
    except ValueError as exc:
        rollback()
        return jsonify({"detail": str(exc)}), 500
    except HTTPError as exc:
        rollback()
        if exc.code == 404:
            return jsonify({"detail": f"stellar-api game {game_id} not found"}), 404
        return jsonify({"detail": f"stellar-api request failed with status {exc.code}"}), 502
    except URLError as exc:
        rollback()
        return jsonify({"detail": f"stellar-api request failed: {exc.reason}"}), 502
    except TimeoutError:
        rollback()
        return jsonify({"detail": "stellar-api request timed out"}), 504

    return jsonify(payload), 200
