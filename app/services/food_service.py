import httpx
from sqlalchemy.orm import Session
from app.models import models
from app.core.config import settings

USDA_SEARCH_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
USDA_DETAILS_URL = "https://api.nal.usda.gov/fdc/v1/food/"

NUTRIENT_MAP = {
    "calories": {"ids": [1008, 208], "nums": ["208", "1008"], "name": "energy"}, # Removed 1062
    "protein": {"ids": [1003, 203], "nums": ["203", "1003"], "name": "protein"},
    "fat": {"ids": [1004, 204], "nums": ["204", "1004"], "name": "lipid"},
    "carbs": {"ids": [1005, 205], "nums": ["205", "1005"], "name": "carbohydrate"},
    "vitamin_c": {"ids": [1162, 401], "nums": ["401", "1162"], "name": "vitamin c"},
    "vitamin_d": {"ids": [1114, 328, 1110], "nums": ["328", "1114", "324"], "name": "vitamin d"},
    "vitamin_a": {"ids": [1106, 320, 1104], "nums": ["320", "1106", "318"], "name": "vitamin a"},
    "vitamin_b12": {"ids": [1178, 418], "nums": ["418", "1178"], "name": "vitamin b-12"},
    "calcium": {"ids": [1087, 301], "nums": ["301", "1087"], "name": "calcium"},
    "iron": {"ids": [1089, 303], "nums": ["303", "1089"], "name": "iron"},
    "magnesium": {"ids": [1090, 304], "nums": ["304", "1090"], "name": "magnesium"},
    "zinc": {"ids": [1095, 309], "nums": ["309", "1095"], "name": "zinc"},
}

async def search_usda_foods(query: str):
    async with httpx.AsyncClient() as client:
        response = await client.get(
            USDA_SEARCH_URL,
            params={"api_key": settings.USDA_API_KEY, "query": query, "pageSize": 10}
        )
        if response.status_code != 200:
            return []
        return response.json().get("foods", [])

async def get_and_cache_food(db: Session, usda_id: str) -> models.SavedFood:
    cached = db.query(models.SavedFood).filter(models.SavedFood.usda_id == str(usda_id)).first()
    if cached:
        return cached

    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{USDA_DETAILS_URL}{usda_id}",
            params={"api_key": settings.USDA_API_KEY}
        )
        if response.status_code != 200:
            return None
        
        data = response.json()
        extracted = {k: 0.0 for k in NUTRIENT_MAP}

        for item in data.get("foodNutrients", []):
                    n_info = item.get("nutrient", {})
                    n_id = n_info.get("id") or item.get("nutrientId")
                    n_num = str(n_info.get("number") or item.get("nutrientNumber") or "")
                    n_name = str(n_info.get("name") or item.get("nutrientName") or "").lower()
                    unit = str(item.get("unitName") or n_info.get("unitName") or "").lower() # ADD THIS
                    
                    raw_amt = item.get("amount") if item.get("amount") is not None else item.get("value", 0.0)
                    try:
                        val = float(raw_amt or 0.0)
                    except (ValueError, TypeError):
                        val = 0.0

                    for key, config in NUTRIENT_MAP.items():
                        # ADD THIS CHECK: Block kJ from being matched as calories
                        if key == "calories" and unit == "kj":
                            continue
                            
                        if (n_id in config["ids"]) or (n_num in config["nums"]) or (config["name"] in n_name):
                            # Only overwrite if it's currently 0 (prevents a later wrong match from overwriting a good one)
                            if extracted[key] == 0.0:
                                extracted[key] = val
                            break

        new_food = models.SavedFood(
            usda_id=str(usda_id),
            name=data.get("description", "Unknown Food"),
            calories_per_100g=extracted["calories"],
            protein_per_100g=extracted["protein"],
            carbs_per_100g=extracted["carbs"],
            fat_per_100g=extracted["fat"],
            vitamin_c_per_100g=extracted["vitamin_c"],
            vitamin_d_per_100g=extracted["vitamin_d"],
            vitamin_a_per_100g=extracted["vitamin_a"],
            vitamin_b12_per_100g=extracted["vitamin_b12"],
            calcium_per_100g=extracted["calcium"],
            iron_per_100g=extracted["iron"],
            magnesium_per_100g=extracted["magnesium"],
            zinc_per_100g=extracted["zinc"],
        )
        db.add(new_food)
        db.commit()
        db.refresh(new_food)
        return new_food