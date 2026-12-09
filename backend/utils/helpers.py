"""Small shared helpers for request parsing and common queries."""

import json


def to_float(value):
    """Convert form input to float. Empty strings and junk become None."""
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def to_int(value):
    number = to_float(value)
    return int(round(number)) if number is not None else None


def to_bool(value):
    """Accepts True/False, "true"/"false", 1/0. Anything else becomes None."""
    if isinstance(value, bool):
        return value
    if value in (None, ""):
        return None
    if str(value).strip().lower() in ("true", "1", "yes", "on"):
        return True
    if str(value).strip().lower() in ("false", "0", "no", "off"):
        return False
    return None


def latest_progress(user_id):
    from models.progress import Progress

    return (
        Progress.query
        .filter_by(user_id=user_id)
        .order_by(Progress.created_at.desc())
        .first()
    )


def current_weight(user):
    """Latest logged weight, falling back to the weight in the profile."""
    latest = latest_progress(user.id)
    if latest and latest.weight is not None:
        return latest.weight
    return user.weight


def latest_meal_plan(user_id):
    """Returns (meal_plan_dict, created_at) or (None, None)."""
    from models.meal_plan import MealPlan

    row = (
        MealPlan.query
        .filter_by(user_id=user_id)
        .order_by(MealPlan.created_at.desc())
        .first()
    )
    if row is None:
        return None, None
    try:
        return json.loads(row.meal_json), row.created_at
    except (TypeError, ValueError):
        return None, row.created_at
