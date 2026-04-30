from datetime import datetime, UTC
from flask import request
from app.extensions import db_session
from app.models import VisitTracker


def get_client_ip():
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()

    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip.strip()

    return request.remote_addr


def track_visit(payload: dict | None = None):

    ip_address = get_client_ip()

    """Track a visit based on the client's IP address and optional country information. Return nothing if not trackable."""
    if not ip_address:
        return {
            "ip_address": None,
            "country": None,
            "visit_count": 0,
            "first_visited_at": None,
            "last_visited_at": None,
            "tracked": False,
        }

    country = (payload or {}).get("country")

    existing = VisitTracker.query.filter_by(ip_address=ip_address).first()

    if existing is None:
        existing = VisitTracker(
            ip_address=ip_address,
            country=country,
            visit_count=1,
        )
        db_session.add(existing)
    else:
        existing.visit_count += 1
        existing.last_visited_at = datetime.now(UTC)

        if country and not existing.country:
            existing.country = country

    db_session.commit()

    return {
        "ip_address": existing.ip_address,
        "country": existing.country,
        "visit_count": existing.visit_count,
        "first_visited_at": existing.first_visited_at.isoformat(),
        "last_visited_at": existing.last_visited_at.isoformat(),
    }
