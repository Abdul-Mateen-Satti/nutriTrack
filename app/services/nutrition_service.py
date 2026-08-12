from datetime import date
from typing import Optional
from app.models import models

ACTIVITY_MULTIPLIERS = {
    "sedentary": 1.2,
    "lightly_active": 1.375,
    "moderately_active": 1.55,
    "very_active": 1.725,
    "extra_active": 1.9,
}

GOAL_ADJUSTMENTS = {
    "weight_loss": -500,
    "maintenance": 0,
    "weight_gain": 500,
}

MIN_SAFE_CALORIES = {"male": 1500, "female": 1200}

def calculate_age(dob: date) -> int:
    today = date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

def calculate_bmr_tdee(
    user: models.User, 
    custom_weight_kg: Optional[float] = None, 
    custom_age: Optional[int] = None,
    custom_height_cm: Optional[float] = None,
    custom_gender: Optional[str] = None
) -> Optional[dict]:
    weight = custom_weight_kg or user.weight_kg
    height = custom_height_cm or user.height_cm
    gender = custom_gender or user.gender
    
    age = custom_age
    if age is None and user.dob:
        age = calculate_age(user.dob)

    if not all([weight, height, age, gender]):
        return None

    gender_str = str(gender).lower()
    gender_offset = 5 if gender_str == "male" else -161
    activity = user.activity_level or "sedentary"
    goal = user.goal or "maintenance"

    bmr = round((10 * weight) + (6.25 * height) - (5 * age) + gender_offset, 2)
    multiplier = ACTIVITY_MULTIPLIERS.get(activity, 1.2)
    tdee = round(bmr * multiplier, 2)
    
    raw_target = round(tdee + GOAL_ADJUSTMENTS.get(goal, 0), 2)
    
    # Calorie floor protection
    floor = MIN_SAFE_CALORIES.get(gender_str, 1200)
    floor_applied = raw_target < floor
    target_calories = floor if floor_applied else raw_target

    return {
        "age_used": age,
        "weight_used_kg": weight,
        "height_used_cm": height,
        "gender_used": gender,
        "bmr": bmr,
        "tdee": tdee,
        "target_calories": target_calories,
        "floor_applied": floor_applied,
    }