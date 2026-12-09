"""
Gemini-powered plan generation.

Every public function returns a validated dict or raises AIServiceError,
so routes never store a broken/empty plan in the database.
"""

import json
import os

from utils.helpers import current_weight

# Tried in order: if one is overloaded (503), rate-limited (429) or retired
# (404), the next is used. Override with GEMINI_MODELS="model-a,model-b".
DEFAULT_MODELS = "gemini-2.5-flash,gemini-3.1-flash-lite,gemini-3.5-flash"

# Errors that will not be fixed by trying another model (bad key, bad request).
FATAL_STATUS_CODES = {400, 401, 403}

MAX_PROGRESS_ENTRIES = 30  # keep prompts short: last ~month of logs is enough

_client = None


class AIServiceError(Exception):
    """Raised when the AI service is unavailable or returns unusable output."""


def _get_client():
    """Create the Gemini client on first use, so the app still starts without a key."""
    global _client

    if _client is not None:
        return _client

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise AIServiceError(
            "GEMINI_API_KEY is not set on the server. Add it to backend/.env "
            "locally or to your hosting provider's environment variables."
        )

    from google import genai

    _client = genai.Client(api_key=api_key)
    return _client


def _call_gemini(prompt, max_tokens):
    client = _get_client()

    raw = os.getenv("GEMINI_MODELS") or os.getenv("GEMINI_MODEL") or DEFAULT_MODELS
    models = [m.strip() for m in raw.split(",") if m.strip()]

    config = {
        "response_mime_type": "application/json",
        "temperature": 0.2,
        "max_output_tokens": max_tokens,
    }

    errors = []

    for model in models:
        model_config = dict(config)
        if model.startswith("gemini-2.5"):
            # Turn off "thinking" on 2.5 models: much faster, same quality here.
            model_config["thinking_config"] = {"thinking_budget": 0}

        try:
            response = client.models.generate_content(
                model=model, contents=prompt, config=model_config
            )
        except Exception as exc:  # overloaded, quota, retired model, network...
            code = getattr(exc, "code", None)
            errors.append(f"{model}: {getattr(exc, 'message', None) or exc}")
            print(f"[ai] {model} failed ({code}): {str(exc)[:200]}")
            if code in FATAL_STATUS_CODES:
                break
            continue

        text = (response.text or "").strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            errors.append(f"{model}: returned invalid JSON")
            print(f"[ai] {model} returned invalid JSON")
            continue

    raise AIServiceError(
        "The AI service is busy or unavailable right now. Please try again in a minute. "
        f"(Details: {' | '.join(errors)[:400]})"
    )


# ---------------------------------------------------------------------------
# Prompt building blocks
# ---------------------------------------------------------------------------

def _progress_text(progress):
    recent = sorted(progress, key=lambda p: p.created_at)[-MAX_PROGRESS_ENTRIES:]

    if not recent:
        return "No progress logged yet."

    lines = []
    for p in recent:
        diet = {True: "yes", False: "no"}.get(getattr(p, "diet_followed", None), "not logged")
        lines.append(
            f"- {p.created_at.strftime('%Y-%m-%d')}: weight {p.weight} kg, "
            f"body fat {p.body_fat}%, sleep {p.sleep} h, water {p.water} L, "
            f"energy {p.energy}/10, workout done: {p.workout_completed}, "
            f"followed meal plan: {diet}, notes: {p.notes or '-'}"
        )
    return "\n".join(lines)


def _user_block(user, include_training=True):
    weight_now = current_weight(user)

    lines = [
        f"- Age: {user.age}",
        f"- Gender: {user.gender}",
        f"- Height: {user.height} cm",
        f"- Starting weight: {user.weight} kg",
        f"- Current weight: {weight_now} kg",
        f"- Goal weight: {user.goal_weight} kg",
        f"- Fitness goal: {user.goal}",
        f"- Activity level: {user.activity}",
        f"- Diet preference: {user.diet or 'none'}",
        f"- Medical conditions: {user.conditions or 'none'}",
    ]

    if include_training:
        lines += [
            f"- Workout days per week: {user.workout_days}",
            f"- Preferred workout type: {user.workout_type}",
            f"- Session duration: {user.duration} minutes",
            f"- Available equipment: {user.equipment or 'not specified, assume bodyweight only'}",
            f"- Average sleep: {user.sleep} hours",
            f"- Daily water intake: {user.water} liters",
        ]

    return "\n".join(lines)


WORKOUT_FORMAT = """
{
  "workout": [
    {
      "day": "Monday",
      "focus": "Chest & Triceps",
      "warmup": ["5 minutes brisk walk"],
      "exercises": [
        {"name": "Bench Press", "sets": 4, "reps": "8-10", "rest": "90 seconds"}
      ],
      "cooldown": ["Chest stretch"],
      "nutrition_tip": "Eat lean protein after training."
    }
  ]
}
"""

MEAL_FORMAT = """
{
  "daily_calories": 2200,
  "protein": "160g",
  "carbs": "220g",
  "fat": "60g",
  "meal_plan": [
    {"meal": "Breakfast", "foods": ["3 eggs", "2 slices whole wheat toast", "1 banana"], "calories": 550}
  ]
}
"""


def _validate_workout(plan):
    if not isinstance(plan, dict) or not isinstance(plan.get("workout"), list) or not plan["workout"]:
        raise AIServiceError("AI returned a workout plan in an unexpected format. Please try again.")
    return plan


def _validate_meal(plan):
    if not isinstance(plan, dict) or not isinstance(plan.get("meal_plan"), list) or not plan["meal_plan"]:
        raise AIServiceError("AI returned a meal plan in an unexpected format. Please try again.")
    return plan


# ---------------------------------------------------------------------------
# Workout plans
# ---------------------------------------------------------------------------

def generate_plan(user, progress):
    prompt = f"""
You are an expert certified fitness coach and personal trainer.
Create a personalized weekly workout plan for this user.

User information:
{_user_block(user)}

Requirements:
- Create exactly {user.workout_days} workout days.
- Match the fitness goal and the preferred workout type.
- Each workout must fit within {user.duration} minutes.
- Include warm-up and cool-down.
- Include sets, reps and rest time for every exercise.
- Only include exercises that can be done with the available equipment.
- Avoid exercises that may be unsafe given the medical conditions.
- Vary the workouts across the week.
- Add one nutrition tip for each day.

Return ONLY valid JSON in this format:
{WORKOUT_FORMAT}
"""
    return _validate_workout(_call_gemini(prompt, 16384))


def regenerate_plan(user, progress):
    prompt = f"""
You are an expert certified fitness coach and personal trainer.
The user has been following a workout plan. Analyze their recent progress
and create an UPDATED weekly workout plan.

User information:
{_user_block(user)}

Recent progress log (oldest first):
{_progress_text(progress)}

Instructions:
- If workouts are completed consistently, slightly increase intensity.
- If workouts are often missed, reduce volume to improve adherence.
- Take sleep, energy, hydration and weight trend into account.
- Keep the same fitness goal.
- Create exactly {user.workout_days} workout days of at most {user.duration} minutes.
- Include warm-up, cool-down, sets, reps and rest time.
- Only include exercises that can be done with the available equipment.
- Avoid exercises that may be unsafe given the medical conditions.
- Add one nutrition tip for each day.

Return ONLY valid JSON in this format:
{WORKOUT_FORMAT}
"""
    return _validate_workout(_call_gemini(prompt, 16384))


# ---------------------------------------------------------------------------
# Meal plans
# ---------------------------------------------------------------------------

def _calorie_instruction(calorie_target, diet_check):
    """
    Anchor Gemini to a calculated calorie number instead of letting it guess.
    When a Diet Check result is available, explain why the target changed.
    """
    if diet_check and diet_check.get("status") == "ok":
        return (
            f"- The user's measured weight trend is {diet_check['actual_weekly_change']:+.2f} kg/week "
            f"on {diet_check['intake_calories']} kcal/day (diet check verdict: "
            f"{diet_check['verdict_label']}).\n"
            f"- Their measured maintenance is about {diet_check['measured_tdee']} kcal/day.\n"
            f"- Set daily_calories to {diet_check['recommended_calories']} kcal "
            f"(within +/- 50 kcal). This number is calculated from real data: do not change it."
        )

    if calorie_target:
        return (
            f"- Set daily_calories to about {calorie_target} kcal "
            "(calculated with the Mifflin-St Jeor equation for this user's goal)."
        )

    return "- Calculate an appropriate daily calorie intake for the goal."


def generate_meal_plan(user, calorie_target=None):
    prompt = f"""
You are an expert certified nutritionist.
Create a personalized one-day meal plan for this user.

User information:
{_user_block(user, include_training=False)}

Requirements:
{_calorie_instruction(calorie_target, None)}
- Include Breakfast, Lunch, Dinner and 2 healthy snacks.
- Give estimated calories for each meal; they must add up to daily_calories.
- Give daily protein, carbohydrate and fat targets in grams.
- Respect the diet preference and avoid foods that conflict with the medical conditions.
- If the diet preference names a cuisine or region (e.g. Pakistani, desi, Arabic), build the meals from
  everyday dishes of that cuisine (e.g. roti, daal, chicken karahi) with realistic portions.
- Use foods that are easy to find and give portion sizes.

Return ONLY valid JSON in this format:
{MEAL_FORMAT}
"""
    return _validate_meal(_call_gemini(prompt, 16384))


def regenerate_meal_plan(user, progress, calorie_target=None, diet_check=None):
    prompt = f"""
You are an expert certified nutritionist.
The user has been following a meal plan. Analyze their recent progress and
create an UPDATED one-day meal plan.

User information:
{_user_block(user, include_training=False)}

Recent progress log (oldest first):
{_progress_text(progress)}

Requirements:
{_calorie_instruction(calorie_target, diet_check)}
- Adjust protein for the goal (roughly 1.6-2.2 g per kg of body weight for fat loss or muscle gain).
- Suggest healthier food choices based on the notes, energy and sleep.
- Include Breakfast, Lunch, Dinner and 2 healthy snacks.
- Give estimated calories for each meal; they must add up to daily_calories.
- Respect the diet preference and avoid foods that conflict with the medical conditions.
- If the diet preference names a cuisine or region (e.g. Pakistani, desi, Arabic), build the meals from
  everyday dishes of that cuisine (e.g. roti, daal, chicken karahi) with realistic portions.

Return ONLY valid JSON in this format:
{MEAL_FORMAT}
"""
    return _validate_meal(_call_gemini(prompt, 16384))
