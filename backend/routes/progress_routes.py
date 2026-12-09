from datetime import datetime, time

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from database.db import db
from models.progress import Progress
from utils.helpers import to_float, to_int, to_bool
from utils.validators import validate_progress

progress_bp = Blueprint("progress", __name__)


def _serialize(p):
    return {
        "id": p.id,
        "created_at": p.created_at.isoformat() + "Z",  # UTC; the browser shows local time
        "weight": p.weight,
        "body_fat": p.body_fat,
        "sleep": p.sleep,
        "water": p.water,
        "energy": p.energy,
        "workout_completed": bool(p.workout_completed),
        "diet_followed": p.diet_followed,
        "notes": p.notes,
    }


@progress_bp.route("/progress", methods=["POST"])
@jwt_required()
def add_progress():
    data = request.get_json(silent=True) or {}

    values = {
        "weight": to_float(data.get("weight")),
        "body_fat": to_float(data.get("body_fat")),
        "sleep": to_float(data.get("sleep")),
        "water": to_float(data.get("water")),
        "energy": to_int(data.get("energy")),
        "workout_completed": bool(to_bool(data.get("workout_completed"))),
        "diet_followed": to_bool(data.get("diet_followed")),
        "notes": (data.get("notes") or "").strip() or None,
    }

    error = validate_progress(values)
    if error:
        return jsonify({"success": False, "message": error}), 400

    user_id = int(get_jwt_identity())

    # One entry per day: logging again today updates today's entry.
    start_of_today = datetime.combine(datetime.utcnow().date(), time.min)
    today_entry = (
        Progress.query
        .filter(Progress.user_id == user_id, Progress.created_at >= start_of_today)
        .order_by(Progress.created_at.desc())
        .first()
    )

    if today_entry:
        for field, value in values.items():
            setattr(today_entry, field, value)
        message = "Today's progress entry was updated."
    else:
        db.session.add(Progress(user_id=user_id, **values))
        message = "Progress added successfully."

    db.session.commit()

    return jsonify({"success": True, "message": message})


@progress_bp.route("/progress", methods=["GET"])
@jwt_required()
def get_progress():
    user_id = int(get_jwt_identity())

    progress = (
        Progress.query
        .filter_by(user_id=user_id)
        .order_by(Progress.created_at.desc())
        .all()
    )

    return jsonify([_serialize(p) for p in progress])
