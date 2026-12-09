from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from database.db import db
from models.user import User
from utils.helpers import to_float, to_int
from utils.validators import validate_profile

profile_bp = Blueprint("profile", __name__)


@profile_bp.route("/save_profile", methods=["POST"])
@jwt_required()
def save_profile():
    data = (request.get_json(silent=True) or {}).get("profile") or {}

    profile = {
        "age": to_int(data.get("age")),
        "gender": (data.get("gender") or "").strip().lower(),
        "height": to_float(data.get("height")),
        "weight": to_float(data.get("weight")),
        "goalWeight": to_float(data.get("goalWeight")),
        "goal": (data.get("goal") or "").strip().lower(),
        "activity": (data.get("activity") or "").strip().lower(),
        "workoutDays": to_int(data.get("workoutDays")),
        "workoutType": (data.get("workoutType") or "").strip(),
        "duration": to_int(data.get("duration")),
        "diet": (data.get("diet") or "").strip(),
        "conditions": (data.get("conditions") or "").strip(),
        "sleep": to_float(data.get("sleep")),
        "water": to_float(data.get("water")),
        "equipment": (data.get("equipment") or "").strip()[:50],
    }

    error = validate_profile(profile)
    if error:
        return jsonify({"success": False, "message": error}), 400

    user = db.session.get(User, int(get_jwt_identity()))
    if user is None:
        return jsonify({"success": False, "message": "User not found"}), 404

    user.age = profile["age"]
    user.gender = profile["gender"]
    user.height = profile["height"]
    user.weight = profile["weight"]
    user.goal_weight = profile["goalWeight"]
    user.goal = profile["goal"]
    user.activity = profile["activity"]
    user.workout_days = profile["workoutDays"]
    user.workout_type = profile["workoutType"]
    user.duration = profile["duration"]
    user.diet = profile["diet"]
    user.conditions = profile["conditions"]
    user.sleep = profile["sleep"]
    user.water = profile["water"]
    user.equipment = profile["equipment"] or None

    db.session.commit()

    return jsonify({"success": True, "message": "Profile saved successfully."})


@profile_bp.route("/get_profile", methods=["GET"])
@jwt_required()
def get_profile():
    user = db.session.get(User, int(get_jwt_identity()))
    if user is None:
        return jsonify({"success": False, "message": "User not found", "exists": False}), 404

    return jsonify({
        "success": True,
        "message": "Profile retrieved successfully",
        "exists": user.age is not None,
        "profile": {
            "age": user.age,
            "gender": user.gender,
            "height": user.height,
            "weight": user.weight,
            "goalWeight": user.goal_weight,
            "goal": user.goal,
            "activity": user.activity,
            "workoutDays": user.workout_days,
            "workoutType": user.workout_type,
            "duration": user.duration,
            "diet": user.diet,
            "conditions": user.conditions,
            "sleep": user.sleep,
            "water": user.water,
            "equipment": user.equipment,
        },
    })
