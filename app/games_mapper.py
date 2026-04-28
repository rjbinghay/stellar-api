import json
from datetime import date, datetime

from app.models import RawgGame, RawgGameDetail


def parse_date(value):
    if not value:
        return None
    return date.fromisoformat(value)


def parse_datetime(value):
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def to_json(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def build_game(record: dict) -> RawgGame:
    return RawgGame(
        rawg_id=record["id"],
        slug=record.get("slug"),
        name=record.get("name") or "",
        released=parse_date(record.get("released")),
        tba=bool(record.get("tba", False)),
        background_image=record.get("background_image"),
        rating=record.get("rating"),
        rating_top=record.get("rating_top"),
        ratings_count=record.get("ratings_count"),
        reviews_text_count=record.get("reviews_text_count"),
        added=record.get("added"),
        metacritic=record.get("metacritic"),
        playtime=record.get("playtime"),
        suggestions_count=record.get("suggestions_count"),
        updated=parse_datetime(record.get("updated")),
        reviews_count=record.get("reviews_count"),
        saturated_color=record.get("saturated_color"),
        dominant_color=record.get("dominant_color"),
        esrb_rating_json=to_json(record.get("esrb_rating")),
        added_by_status_json=to_json(record.get("added_by_status")),
        raw_json=to_json(record),
    )


def build_game_detail(record: dict) -> RawgGameDetail:
    return RawgGameDetail(
        id=record["id"],
        slug=record.get("slug") or "",
        name=record.get("name") or "",
        name_original=record.get("name_original"),
        description=record.get("description"),
        raw_json=to_json(record),
    )
