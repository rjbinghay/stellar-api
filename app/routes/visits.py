from flask import Blueprint, jsonify, request
from app.visit_service import track_visit

visits_bp = Blueprint("visits", __name__, url_prefix="/visits")


@visits_bp.post("/track")
def track_visitor():
    payload = request.get_json(silent=True) or {}
    visit = track_visit(payload)
    return jsonify(visit), 200
