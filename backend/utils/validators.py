"""
Input validation. Each validator returns an error message, or None if valid.
Values are expected to be already converted to numbers (see utils/helpers.py).
"""

GENDERS = ["male", "female"]
GOALS = ["fat loss", "muscle gain", "maintenance", "recomposition", "endurance"]
ACTIVITIES = ["sedentary", "lightly active", "moderately active", "very active", "extremely active"]


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_range(value, label, low, high, unit="", required=True, integer=False):
    if value is None:
        return f"{label} is required." if required else None

    if not _is_number(value):
        return f"{label} must be a number."

    if integer and int(value) != value:
        return f"{label} must be a whole number."

    if value < low or value > high:
        return f"{label} must be between {low} and {high}{unit}."

    return None


def _check_choice(value, label, choices):
    if not value:
        return f"{label} is required."
    if str(value).strip().lower() not in choices:
        return f"{label} must be one of: {', '.join(choices)}."
    return None


def validate_weight(weight, label="Weight"):
    return _check_range(weight, label, 20, 400, " kg")


def validate_profile(profile):
    checks = [
        _check_range(profile.get("age"), "Age", 10, 100, integer=True),
        _check_choice(profile.get("gender"), "Gender", GENDERS),
        _check_range(profile.get("height"), "Height", 100, 250, " cm"),
        validate_weight(profile.get("weight")),
        validate_weight(profile.get("goalWeight"), "Goal weight"),
        _check_choice(profile.get("goal"), "Goal", GOALS),
        _check_choice(profile.get("activity"), "Activity level", ACTIVITIES),
        _check_range(profile.get("workoutDays"), "Workout days", 1, 7, integer=True),
        _check_range(profile.get("duration"), "Workout duration", 15, 180, " minutes", integer=True),
        _check_range(profile.get("sleep"), "Sleep", 0, 24, " hours"),
        _check_range(profile.get("water"), "Water intake", 0, 10, " liters"),
    ]
    return next((error for error in checks if error), None)


def validate_progress(values):
    checks = [
        validate_weight(values.get("weight")),
        _check_range(values.get("body_fat"), "Body fat", 2, 70, "%", required=False),
        _check_range(values.get("sleep"), "Sleep", 0, 24, " hours", required=False),
        _check_range(values.get("water"), "Water", 0, 10, " liters", required=False),
        _check_range(values.get("energy"), "Energy", 1, 10, required=False, integer=True),
    ]
    return next((error for error in checks if error), None)
