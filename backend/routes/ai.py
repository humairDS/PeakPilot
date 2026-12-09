import json

from flask import Blueprint, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from database.db import db
from models.user import User
from models.plan import Plan
from models.progress import Progress
from models.meal_plan import MealPlan
from ml.recommender import get_recommendation, profile_from_user
from ml.diet_evaluator import evaluate_diet
from services.ai_service import (
    AIServiceError,
    generate_plan,
    regenerate_plan,
    generate_meal_plan,
    regenerate_meal_plan,
)
from utils.helpers import latest_meal_plan

ai_bp = Blueprint("ai", __name__, url_prefix="/api")

PROFILE_FIELDS = ["age", "gender", "height", "weight", "goal", "activity", "workout_days", "duration"]


def _current_user():
    user = db.session.get(User, int(get_jwt_identity()))
    if user is None:
        return None, (jsonify({"error": "User not found."}), 404)
    return user, None


def _profile_incomplete(user):
    missing = [field for field in PROFILE_FIELDS if not getattr(user, field)]
    if missing:
        return jsonify({
            "error": "Complete your profile before generating a plan.",
            "missing_fields": missing,
        }), 400
    return None


def _user_progress(user_id):
    return Progress.query.filter_by(user_id=user_id).order_by(Progress.created_at.asc()).all()


def _ml_calorie_target(user):
    result = get_recommendation(profile_from_user(user))
    return result.get("target_calories") if result.get("success") else None


def _ai_error(exc):
    db.session.rollback()
    return jsonify({"error": str(exc)}), 502


# ---------------------------------------------------------------------------
# Workout plans
# ---------------------------------------------------------------------------

def _create_workout(builder):
    user, error = _current_user()
    if error:
        return error

    incomplete = _profile_incomplete(user)
    if incomplete:
        return incomplete

    try:
        plan = builder(user, _user_progress(user.id))
    except AIServiceError as exc:
        return _ai_error(exc)

    db.session.add(Plan(user_id=user.id, plan_json=json.dumps(plan)))
    db.session.commit()
    return jsonify(plan)


@ai_bp.route("/generate-plan", methods=["POST"])
@jwt_required()
def generate():
    return _create_workout(generate_plan)


@ai_bp.route("/regenerate-plan", methods=["POST"])
@jwt_required()
def regenerate():
    return _create_workout(regenerate_plan)


@ai_bp.route("/plan", methods=["GET"])
@jwt_required()
def get_plan():
    user_id = int(get_jwt_identity())

    latest_plan = (
        Plan.query
        .filter_by(user_id=user_id)
        .order_by(Plan.created_at.desc())
        .first()
    )

    if not latest_plan:
        return jsonify({"message": "No plan found"}), 404

    return jsonify(json.loads(latest_plan.plan_json))


@ai_bp.route("/plans", methods=["GET"])
@jwt_required()
def get_all_plans():
    user_id = int(get_jwt_identity())

    plans = (
        Plan.query
        .filter_by(user_id=user_id)
        .order_by(Plan.created_at.desc())
        .all()
    )

    return jsonify([
        {
            "id": plan.id,
            "created_at": plan.created_at.strftime("%Y-%m-%d %H:%M"),
            "plan": json.loads(plan.plan_json),
        }
        for plan in plans
    ])


# ---------------------------------------------------------------------------
# Meal plans
# ---------------------------------------------------------------------------

def _save_meal(user, meal_plan):
    db.session.add(MealPlan(user_id=user.id, meal_json=json.dumps(meal_plan)))
    db.session.commit()
    return jsonify(meal_plan)


@ai_bp.route("/generate-meal-plan", methods=["POST"])
@jwt_required()
def generate_meal():
    user, error = _current_user()
    if error:
        return error

    incomplete = _profile_incomplete(user)
    if incomplete:
        return incomplete

    try:
        meal_plan = generate_meal_plan(user, calorie_target=_ml_calorie_target(user))
    except AIServiceError as exc:
        return _ai_error(exc)

    return _save_meal(user, meal_plan)


@ai_bp.route("/regenerate-meal-plan", methods=["POST"])
@jwt_required()
def regenerate_meal():
    """
    Builds a new meal plan. If the Diet Check has enough data, the new plan's
    calories come from the user's measured weight trend, not from a guess.
    """
    user, error = _current_user()
    if error:
        return error

    incomplete = _profile_incomplete(user)
    if incomplete:
        return incomplete

    progress = _user_progress(user.id)
    current_meal, meal_created_at = latest_meal_plan(user.id)
    diet_check = evaluate_diet(user, progress, current_meal, meal_created_at)

    try:
        meal_plan = regenerate_meal_plan(
            user,
            progress,
            calorie_target=_ml_calorie_target(user),
            diet_check=diet_check,
        )
    except AIServiceError as exc:
        return _ai_error(exc)

    return _save_meal(user, meal_plan)


@ai_bp.route("/latest-meal-plan", methods=["GET"])
@jwt_required()
def latest_meal():
    meal_plan, _ = latest_meal_plan(int(get_jwt_identity()))

    if not meal_plan:
        return jsonify({"meal_plan": []}), 200

    return jsonify(meal_plan), 200
