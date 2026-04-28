import json

from app.extensions import db_session
from app.rawg_client import fetch_absolute_url, fetch_game_detail, fetch_games, fetch_genres
from app.games_mapper import build_game, build_game_detail, to_json
from app.models import RawgGame, RawgGameChildItem, RawgGameDetail, RawgGenre
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError


ARRAY_FIELDS = (
    "ratings",
    "platforms",
    "parent_platforms",
    "genres",
    "stores",
    "tags",
    "short_screenshots",
)


def refresh_games(target_count: int, page_size: str | None = None, page: str | None = None) -> int:
    payload = fetch_games(page_size=page_size, page=page)
    paginated_payload = fetch_games_paginated(payload, target_count)
    return store_games(paginated_payload)


def refresh_genres(page_size: str | None = None, page: str | None = None) -> int:
    payload = fetch_genres(page_size=page_size, page=page)
    return store_genres(payload)


def get_games():
    records = RawgGame.query.order_by(RawgGame.id.asc()).all()
    return [json.loads(record.raw_json) for record in records]


def search_games(query: str, limit: int = 10):
    normalized_query = query.strip()
    if len(normalized_query) < 2:
        return []

    safe_limit = min(max(limit, 1), 20)
    search_pattern = f"%{escape_like(normalized_query).lower()}%"
    records = (
        RawgGame.query
        .filter(func.lower(RawgGame.name).like(search_pattern, escape="\\"))
        .order_by(RawgGame.name.asc())
        .limit(safe_limit)
        .all()
    )

    return [build_search_result(record) for record in records]


def escape_like(value: str):
    return (
        value
        .replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def build_search_result(record: RawgGame):
    payload = json.loads(record.raw_json)
    return {
        "id": payload.get("id"),
        "name": payload.get("name"),
        "slug": payload.get("slug"),
        "background_image": payload.get("background_image"),
        "released": payload.get("released"),
        "metacritic": payload.get("metacritic"),
        "rating": payload.get("rating"),
        "genres": payload.get("genres") or [],
        "parent_platforms": payload.get("parent_platforms") or [],
        "short_screenshots": payload.get("short_screenshots") or [],
    }


def get_genres():
    records = RawgGenre.query.order_by(RawgGenre.id.asc()).all()
    return [json.loads(record.raw_json) for record in records]


def get_or_fetch_game_detail(game_id: int):
    cached_record = RawgGameDetail.query.get(game_id)
    if cached_record is not None:
        print(f"Cache Record hit for game detail {game_id}")
        return json.loads(cached_record.raw_json), True

    payload = fetch_game_detail(game_id)

    try:
        db_session.add(build_game_detail(payload))
        db_session.commit()
    except IntegrityError as exc:
        db_session.rollback()
        print(
            f"Could not cache RAWG game detail {game_id} due to key constraint: {exc}")
        return payload, False
    except SQLAlchemyError as exc:
        db_session.rollback()
        print(f"Could not cache RAWG game detail {game_id}: {exc}")
        return payload, False

    return payload, False


def rollback():
    db_session.rollback()


def fetch_games_paginated(initial_payload: dict, target_count: int) -> dict:
    results = initial_payload.get("results", [])
    if not isinstance(results, list):
        raise ValueError("RAWG response does not contain a results array")

    if target_count <= 0:
        target_count = len(results)

    combined_results = list(results)
    next_url = initial_payload.get("next")

    while next_url and len(combined_results) < target_count:
        payload = fetch_absolute_url(next_url)
        page_results = payload.get("results", [])
        if not isinstance(page_results, list):
            raise ValueError("RAWG response does not contain a results array")
        combined_results.extend(page_results)
        next_url = payload.get("next")

    return {
        "count": initial_payload.get("count"),
        "next": next_url,
        "previous": initial_payload.get("previous"),
        "results": combined_results[:target_count],
    }


def store_games(payload: dict) -> int:
    results = payload.get("results", [])
    if not isinstance(results, list):
        raise ValueError("RAWG response does not contain a results array")

    db_session.query(RawgGameChildItem).delete()
    db_session.query(RawgGame).delete()

    for record in results:
        game = build_game(record)
        db_session.add(game)
        db_session.flush()

        for array_name in ARRAY_FIELDS:
            items = record.get(array_name) or []
            if not isinstance(items, list):
                continue
            for position, item in enumerate(items):
                db_session.add(
                    RawgGameChildItem(
                        game_id=game.id,
                        array_name=array_name,
                        item_position=position,
                        raw_json=to_json(item),
                    )
                )

    db_session.commit()
    return len(results)


def store_genres(payload: dict) -> int:
    results = payload.get("results", [])
    if not isinstance(results, list):
        raise ValueError("RAWG response does not contain a results array")

    db_session.query(RawgGenre).delete()

    for record in results:
        db_session.add(
            RawgGenre(
                rawg_id=record["id"],
                name=record.get("name") or "",
                slug=record.get("slug") or "",
                games_count=record.get("games_count"),
                image_background=record.get("image_background"),
                raw_json=to_json(record),
            )
        )

    db_session.commit()
    return len(results)
