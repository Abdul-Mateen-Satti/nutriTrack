# app/services/food_service.py

import httpx
from sqlalchemy.orm import Session
from app.models import models
from app.core.config import settings
from http.client import HTTPException

USDA_API_KEY = settings.USDA_API_KEY
BASE_URL = settings.BASE_URL

NUTRIENT_IDS = {
    "calories": 1008,
    "protein": 1003,
    "fat": 1004,
    "carbs": 1005,
}

async def search_usda_foods(query: str):
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{BASE_URL}/foods/search",
                params={"api_key": USDA_API_KEY, "query": query, "pageSize": 10},
                timeout=10.0,
            )
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="USDA API timed out.")
    except httpx.RequestError as e:
        raise HTTPException(status_code=503, detail=f"Network error connecting to USDA: {e}")

    if response.status_code != 200:
        raise HTTPException(status_code=502, detail=f"USDA API returned status {response.status_code}")

    data = response.json()
    return [
        {"usda_id": str(item.get("fdcId")), "name": item.get("description")}
        for item in data.get("foods", [])
    ]

async def get_and_cache_food(db: Session, usda_id: str):
    """Check local DB cache for food; fetch from USDA and cache if missing."""
    # 1. Check DB Cache first
    cached_food = db.query(models.SavedFood).filter(models.SavedFood.usda_id == usda_id).first()
    if cached_food:
        return cached_food

    # 2. Fetch directly from USDA API
    async with httpx.AsyncClient() as client:
        res = await client.get(
            f"{BASE_URL}/food/{usda_id}",
            params={"api_key": USDA_API_KEY}
        )
        if res.status_code != 200:
            return None
        
        food_json = res.json()

    # 3. Extract per-100g macro nutrients safely
    nutrients = {}
    for item in food_json.get("foodNutrients", []):
        nutrient_info = item.get("nutrient", {})
        n_id = nutrient_info.get("id") or item.get("nutrientId")
        amount = item.get("amount") if "amount" in item else item.get("value", 0.0)
        if n_id:
            nutrients[n_id] = amount

    # 4. Insert into saved_foods table
    new_food = models.SavedFood(
        usda_id=usda_id,
        name=food_json.get("description", "Unknown Food"),
        calories_per_100g=nutrients.get(NUTRIENT_IDS["calories"], 0.0),
        protein_per_100g=nutrients.get(NUTRIENT_IDS["protein"], 0.0),
        carbs_per_100g=nutrients.get(NUTRIENT_IDS["carbs"], 0.0),
        fat_per_100g=nutrients.get(NUTRIENT_IDS["fat"], 0.0),
    )

    db.add(new_food)
    db.commit()
    db.refresh(new_food)
    return new_food