"""
Diet accuracy evaluator ("Diet Check").

After the user has followed a meal plan for about a week and logged their
weight, this module answers two questions:

1. How accurate was the plan?
   The plan's calorie target implies an expected weekly weight change
   (energy balance: ~7700 kcal per kg of body weight). We compare it with
   the user's *measured* weight trend.

2. Does the diet need to change?
   We compare the measured trend with a safe target rate for the user's goal
   (e.g. lose ~0.75% of body weight per week for fat loss). From the measured
   trend we also back-calculate the user's real maintenance calories
   ("adaptive TDEE") and recommend a new calorie target.

Why a linear trend instead of first-vs-last weigh-in:
Day-to-day weight swings of 0.5-1.5 kg (water, salt, food in the gut) are
normal. A least-squares line through every weigh-in in the window cancels
most of that noise, so one heavy morning does not flip the verdict.
"""

from datetime import datetime, timedelta

import numpy as np

from ml.bmr import (
    calculate_bmr,
    calculate_tdee,
    normalize_goal,
    rule_based_recommendation,
)

KCAL_PER_KG = 7700

MIN_ENTRIES = 3          # weigh-ins needed before a verdict
MIN_SPAN_DAYS = 6        # about one week of data
MAX_WINDOW_DAYS = 28     # only look at the most recent 4 weeks

MAX_WEEKLY_ADJUSTMENT = 500   # never move calories more than this at once
ACCURACY_ZERO_POINT = 1.0     # kg/week of error at which accuracy reaches 0%

# Target rate of change per week, as a fraction of current body weight.
GOAL_WEEKLY_RATE = {
    "fat loss": -0.0075,
    "weight loss": -0.0075,
    "recomposition": -0.0025,
    "maintenance": 0.0,
    "endurance": 0.0,
    "muscle gain": 0.0025,
    "bulking": 0.0025,
}

VERDICT_LABELS = {
    "on_track": "On track",
    "too_slow": "Progress too slow",
    "too_fast": "Changing too fast",
    "wrong_direction": "Moving the wrong way",
    "drifting": "Drifting from maintenance",
}


def _parse_calories(value):
    """Meal plans come from an LLM, so accept 2200, "2200" or "2,200 kcal"."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    digits = "".join(ch for ch in str(value) if ch.isdigit() or ch == ".")
    try:
        return float(digits) if digits else None
    except ValueError:
        return None


def _mean(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 1) if values else None


def _round_to(value, step):
    return int(round(value / step) * step)


def _select_window(progress, plan_created_at):
    """
    Pick the weigh-ins that belong to the current meal plan.

    Entries logged since the plan was created are what we are judging.
    The last weigh-in before that date is kept as the starting baseline.
    """
    entries = sorted(
        (p for p in progress if p.weight is not None),
        key=lambda p: p.created_at,
    )
    if not entries:
        return []

    cutoff = entries[-1].created_at - timedelta(days=MAX_WINDOW_DAYS)
    entries = [p for p in entries if p.created_at >= cutoff]

    if plan_created_at is None:
        return entries

    after = [p for p in entries if p.created_at >= plan_created_at]
    before = [p for p in entries if p.created_at < plan_created_at]

    baseline = before[-1:] if before else []
    return baseline + after


def _goal_verdict(actual, target, goal):
    """Classify the measured weekly change against the goal's target rate."""
    if target < 0:  # losing weight
        if actual >= 0.1:
            return "wrong_direction"
        if actual > target * 0.5:
            return "too_slow"
        if actual < target * 1.6:
            return "too_fast"
        return "on_track"

    if target > 0:  # gaining weight
        if actual <= -0.1:
            return "wrong_direction"
        if actual < target * 0.5:
            return "too_slow"
        if actual > target * 2.0:
            return "too_fast"
        return "on_track"

    # maintenance / endurance
    return "on_track" if abs(actual) <= 0.25 else "drifting"


def _calorie_floor(gender):
    return 1200 if (gender or "").lower().startswith("f") else 1500


def evaluate_diet(user, progress, meal_plan=None, plan_created_at=None):
    """
    user:            User model instance
    progress:        iterable of Progress rows (any order)
    meal_plan:       dict of the latest meal plan (may be None)
    plan_created_at: datetime when that meal plan was generated (may be None)

    Returns a JSON-serialisable dict. "status" is one of:
        "ok", "insufficient_data", "incomplete_profile"
    """
    if not all([user.age, user.height, user.weight, user.gender]):
        return {
            "status": "incomplete_profile",
            "message": (
                "Complete your profile (age, gender, height, weight) so "
                "PeakPilot can evaluate your diet."
            ),
        }

    window = _select_window(progress, plan_created_at)

    span_days = 0
    if len(window) >= 2:
        span_days = (window[-1].created_at - window[0].created_at).total_seconds() / 86400

    if len(window) < MIN_ENTRIES or span_days < MIN_SPAN_DAYS:
        entries_needed = max(0, MIN_ENTRIES - len(window))
        days_needed = max(0, int(np.ceil(MIN_SPAN_DAYS - span_days)))
        return {
            "status": "insufficient_data",
            "message": (
                "Keep logging your weight. PeakPilot needs about a week of "
                f"weigh-ins on your current plan (at least {MIN_ENTRIES} "
                f"entries over {MIN_SPAN_DAYS}+ days) to judge how well it is working."
            ),
            "entries_logged": len(window),
            "days_covered": round(span_days, 1),
            "entries_needed": entries_needed,
            "days_needed": days_needed,
        }

    goal = normalize_goal(user.goal)
    start_time = window[0].created_at

    days = np.array([(p.created_at - start_time).total_seconds() / 86400 for p in window])
    weights = np.array([float(p.weight) for p in window])

    # ---- Measured trend (least-squares slope) ----
    slope_per_day, intercept = np.polyfit(days, weights, 1)
    actual_weekly = float(slope_per_day * 7)
    trend_start = float(intercept)
    trend_now = float(intercept + slope_per_day * days[-1])

    # ---- Intake: what the user was told to eat ----
    intake = _parse_calories((meal_plan or {}).get("daily_calories"))
    intake_source = "meal_plan"
    if not intake:
        intake = float(rule_based_recommendation(
            weight=trend_start, height=user.height, age=user.age,
            gender=user.gender, activity=user.activity, goal=user.goal,
        )["target_calories"])
        intake_source = "estimated"

    # ---- What the plan predicted (formula maintenance vs intake) ----
    formula_tdee = calculate_tdee(
        calculate_bmr(trend_start, user.height, user.age, user.gender),
        user.activity,
    )
    expected_weekly = (intake - formula_tdee) * 7 / KCAL_PER_KG

    prediction_error = abs(actual_weekly - expected_weekly)
    accuracy = max(0.0, 100.0 * (1 - prediction_error / ACCURACY_ZERO_POINT))

    # ---- Real maintenance calories, measured from the trend ----
    measured_tdee = intake - actual_weekly * KCAL_PER_KG / 7
    measured_tdee = float(np.clip(measured_tdee, 1000, 5500))

    # ---- Goal comparison ----
    goal_weekly = GOAL_WEEKLY_RATE.get(goal, 0.0) * trend_now

    # Stop pushing once the user is at (or past) their goal weight.
    if user.goal_weight:
        if goal_weekly < 0 and trend_now <= user.goal_weight:
            goal_weekly = 0.0
        elif goal_weekly > 0 and trend_now >= user.goal_weight:
            goal_weekly = 0.0

    verdict = _goal_verdict(actual_weekly, goal_weekly, goal)

    # ---- Adherence and recovery signals ----
    diet_logged = [p.diet_followed for p in window if getattr(p, "diet_followed", None) is not None]
    diet_adherence = round(100 * sum(diet_logged) / len(diet_logged)) if diet_logged else None

    weeks = max(span_days / 7, 1)
    workouts_done = sum(1 for p in window if p.workout_completed)
    workouts_planned = round((user.workout_days or 0) * weeks)

    avg_sleep = _mean([p.sleep for p in window])
    avg_water = _mean([p.water for p in window])
    avg_energy = _mean([p.energy for p in window])

    # ---- Recommendation ----
    if verdict == "on_track":
        recommended = intake
    else:
        ideal = measured_tdee + goal_weekly * KCAL_PER_KG / 7
        change = float(np.clip(ideal - intake, -MAX_WEEKLY_ADJUSTMENT, MAX_WEEKLY_ADJUSTMENT))
        recommended = intake + change

    recommended = max(recommended, _calorie_floor(user.gender))
    recommended = _round_to(recommended, 50)
    adjustment = recommended - _round_to(intake, 50)

    # ---- Flags (plain-language observations) ----
    flags = []

    if diet_adherence is not None and diet_adherence < 70:
        flags.append({
            "level": "warning",
            "text": (
                f"You marked the meal plan as followed on only {diet_adherence}% of days. "
                "The result reflects what you actually ate, so stick to the plan for a "
                "week before changing calories."
            ),
        })

    if workouts_planned and workouts_done < 0.6 * workouts_planned:
        flags.append({
            "level": "warning",
            "text": (
                f"{workouts_done} of ~{workouts_planned} planned workouts were logged. "
                "Missed training lowers the calories you burn and slows progress."
            ),
        })

    if avg_sleep is not None and avg_sleep < 7:
        flags.append({
            "level": "info",
            "text": f"Average sleep is {avg_sleep} h. Under 7 h raises hunger and hurts recovery.",
        })

    if avg_water is not None and avg_water < 2:
        flags.append({
            "level": "info",
            "text": f"Average water intake is {avg_water} L. Aim for at least 2-3 L a day.",
        })

    if avg_energy is not None and avg_energy <= 4:
        flags.append({
            "level": "warning",
            "text": (
                f"Average energy is {avg_energy}/10. If this continues, the calorie "
                "deficit may be too aggressive."
            ),
        })

    if goal_weekly < 0 and actual_weekly < goal_weekly * 1.6:
        flags.append({
            "level": "warning",
            "text": "Losing weight this fast risks losing muscle. A slower rate is safer.",
        })

    if span_days < 14 and goal_weekly < 0 and actual_weekly < goal_weekly:
        flags.append({
            "level": "info",
            "text": (
                "The first 1-2 weeks of a diet often show extra loss from water and "
                "glycogen. Treat this result as preliminary."
            ),
        })

    if intake_source == "estimated":
        flags.append({
            "level": "info",
            "text": (
                "No meal plan found, so your intake was estimated from your profile. "
                "Generate a meal plan for a precise evaluation."
            ),
        })

    # ---- Summary sentence ----
    direction = "lost" if actual_weekly < 0 else "gained"
    summary = (
        f"Over {round(span_days)} days you {direction} about "
        f"{abs(actual_weekly):.2f} kg per week. Your plan predicted "
        f"{expected_weekly:+.2f} kg/week, and your goal calls for "
        f"{goal_weekly:+.2f} kg/week."
    )

    if verdict == "on_track":
        advice = "Your diet is working. Keep the current calories."
    elif adjustment == 0:
        advice = "Your calories are already at the safe limit. Focus on consistency and activity."
    else:
        verb = "Increase" if adjustment > 0 else "Reduce"
        advice = f"{verb} daily calories by {abs(adjustment)} kcal to about {recommended} kcal."

    # ---- Chart series ----
    series = []
    for day_offset, entry in zip(days, window):
        series.append({
            "date": entry.created_at.strftime("%Y-%m-%d"),
            "weight": round(float(entry.weight), 2),
            "trend": round(float(intercept + slope_per_day * day_offset), 2),
            "expected": round(float(trend_start + expected_weekly / 7 * day_offset), 2),
            "goal_path": round(float(trend_start + goal_weekly / 7 * day_offset), 2),
        })

    return {
        "status": "ok",
        "verdict": verdict,
        "verdict_label": VERDICT_LABELS[verdict],
        "summary": summary,
        "advice": advice,
        "evaluated_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
        "window": {
            "start": window[0].created_at.strftime("%Y-%m-%d"),
            "end": window[-1].created_at.strftime("%Y-%m-%d"),
            "days": round(span_days, 1),
            "entries": len(window),
        },
        "intake_calories": round(intake),
        "intake_source": intake_source,
        "formula_tdee": round(formula_tdee),
        "measured_tdee": round(measured_tdee),
        "actual_weekly_change": round(actual_weekly, 2),
        "expected_weekly_change": round(expected_weekly, 2),
        "goal_weekly_change": round(goal_weekly, 2),
        "prediction_accuracy": round(accuracy),
        "recommended_calories": recommended,
        "calorie_adjustment": adjustment,
        "adherence": {
            "diet_followed_pct": diet_adherence,
            "workouts_completed": workouts_done,
            "workouts_planned": workouts_planned,
            "avg_sleep": avg_sleep,
            "avg_water": avg_water,
            "avg_energy": avg_energy,
        },
        "flags": flags,
        "series": series,
    }
