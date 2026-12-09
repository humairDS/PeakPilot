"""
Diet Check: tells the user how accurate their current meal plan has been
and whether it needs to change, based on their logged weigh-ins.
See ml/diet_evaluator.py for the method.
"""

from flask import Blueprint, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from database.db import db
from models.user import User
from models.progress import Progress
from ml.diet_evaluator import evaluate_diet
from utils.helpers import latest_meal_plan

accuracy_bp = Blueprint("accuracy", __name__, url_prefix="/api")


@accuracy_bp.route("/diet-check", methods=["GET"])
@jwt_required()
def diet_check():
    user = db.session.get(User, int(get_jwt_identity()))
    if user is None:
        return jsonify({"error": "User not found."}), 404

    progress = Progress.query.filter_by(user_id=user.id).all()
    meal_plan, meal_created_at = latest_meal_plan(user.id)

    return jsonify(evaluate_diet(user, progress, meal_plan, meal_created_at))
