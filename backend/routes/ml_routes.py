from flask import Blueprint, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from models.user import User
from ml.recommender import get_recommendation, profile_from_user
from ml.accuracy import get_model_metrics

ml_bp = Blueprint("ml", __name__, url_prefix="/ml")


@ml_bp.route("/recommendation", methods=["GET"])
@jwt_required()
def recommendation():
    user = User.query.get_or_404(int(get_jwt_identity()))
    result = get_recommendation(profile_from_user(user))

    status_code = 200 if result.get("success") else 400

    return jsonify(result), status_code


@ml_bp.route("/accuracy", methods=["GET"])
def accuracy():
    return jsonify(get_model_metrics())