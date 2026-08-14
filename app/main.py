# app/main.py
import os
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from jose import jwt, JWTError
from datetime import date, timedelta
from typing import List, Optional
import httpx
from pydantic import BaseModel

from app.core.database import engine, Base, get_db
from app.core.config import settings
from app.models import models
from app.services import auth_service, food_service, nutrition_service, llm_service

os.makedirs("static", exist_ok=True)

app = FastAPI(title="NutriTrack API")

USDA_SEARCH_URL = f"{settings.BASE_URL}/search"

Base.metadata.create_all(bind=engine)

security_scheme = HTTPBearer()

# --- Pydantic Schemas ---
class UserCreate(BaseModel):
    email: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class ProfileUpdate(BaseModel):
    username: Optional[str] = None
    dob: Optional[date] = None
    gender: Optional[str] = None
    weight_kg: Optional[float] = None
    height_cm: Optional[float] = None
    activity_level: Optional[str] = None
    goal: Optional[str] = None

class UserResponse(BaseModel):
    id: int
    email: str
    username: Optional[str] = None
    dob: Optional[date] = None
    gender: Optional[str] = None
    weight_kg: Optional[float] = None
    height_cm: Optional[float] = None
    activity_level: Optional[str] = None
    goal: Optional[str] = None

    model_config = {"from_attributes": True}

class TargetsResponse(BaseModel):
    age_used: int
    weight_used_kg: float
    height_used_cm: float
    gender_used: str
    bmr: float
    tdee: float
    target_calories: float
    floor_applied: bool

class FoodResponse(BaseModel):
    id: int
    usda_id: str
    name: str
    calories_per_100g: float
    protein_per_100g: float
    carbs_per_100g: float
    fat_per_100g: float
    vitamin_c_per_100g: float
    vitamin_d_per_100g: float
    vitamin_a_per_100g: float
    vitamin_b12_per_100g: float
    calcium_per_100g: float
    iron_per_100g: float
    magnesium_per_100g: float
    zinc_per_100g: float

    model_config = {"from_attributes": True}

class LogCreate(BaseModel):
    saved_food_id: int
    quantity_g: float
    logged_date: Optional[date] = None
    meal_type: str

class FoodLogResponse(BaseModel):
    id: int
    saved_food_id: int
    food_name_at_log: str
    quantity_g: float
    logged_date: date
    meal_type: str
    calories: float
    protein_g: float
    carbs_g: float
    fat_g: float
    vitamin_c: float
    vitamin_d: float
    vitamin_a: float
    vitamin_b12: float
    calcium: float
    iron: float
    magnesium: float
    zinc: float

    model_config = {"from_attributes": True}

class DailyLogSummary(BaseModel):
    logged_date: date
    total_calories: float
    total_protein_g: float
    total_carbs_g: float
    total_fat_g: float
    total_vitamin_c: float
    total_vitamin_d: float
    total_vitamin_a: float
    total_vitamin_b12: float
    total_calcium: float
    total_iron: float
    total_magnesium: float
    total_zinc: float
    entries: List[FoodLogResponse]

class QuestionRequest(BaseModel):
    question: str

class AIResponse(BaseModel):
    answer: str

# --- Auth Dependency ---
def get_current_user(
    auth: HTTPAuthorizationCredentials = Depends(security_scheme), 
    db: Session = Depends(get_db)
):
    token = auth.credentials
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, auth_service.SECRET_KEY, algorithms=[auth_service.ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
        
    user = db.query(models.User).filter(models.User.email == email).first()
    if user is None:
        raise credentials_exception
    return user

# --- Auth & Profile ---
@app.post("/signup", response_model=UserResponse)
def signup(user: UserCreate, db: Session = Depends(get_db)):
    if db.query(models.User).filter(models.User.email == user.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    hashed_pwd = auth_service.get_password_hash(user.password)
    new_user = models.User(email=user.email, hashed_password=hashed_pwd)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user

@app.post("/login", response_model=Token)
def login(credentials: UserCreate, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == credentials.email).first()
    if not user or not auth_service.verify_password(credentials.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    access_token = auth_service.create_access_token(data={"sub": user.email})
    return {"access_token": access_token, "token_type": "bearer"}

# Get current user's profile
@app.get("/me", response_model=UserResponse)
def read_users_me(current_user: models.User = Depends(get_current_user)):
    return current_user
# Update current user's profile
@app.patch("/me/profile", response_model=UserResponse)
def update_profile(
    payload: ProfileUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(current_user, field, value)
    db.commit()
    db.refresh(current_user)
    return current_user

@app.get("/me/targets", response_model=TargetsResponse)
def get_user_targets(
    age: Optional[int] = None,
    weight_kg: Optional[float] = None,
    height_cm: Optional[float] = None,
    gender: Optional[str] = None,
    current_user: models.User = Depends(get_current_user)
):
    targets = nutrition_service.calculate_bmr_tdee(
        user=current_user, 
        custom_weight_kg=weight_kg, 
        custom_age=age,
        custom_height_cm=height_cm,
        custom_gender=gender
    )
    if not targets:
        raise HTTPException(status_code=400, detail="Incomplete user profile.")
    return targets

# --- Food & Logging ---
@app.get("/foods/search")
async def search_usda_foods(query: str):
    async with httpx.AsyncClient() as client:
        response = await client.get(
            USDA_SEARCH_URL,
            params={
                "api_key": settings.USDA_API_KEY, 
                "query": query, 
                "pageSize": 10
            }
        )
        if response.status_code != 200:
            return []
        
        raw_foods = response.json().get("foods", [])
        
        # Sanitize raw USDA response into clean summary objects
        results = []
        for food in raw_foods:
            results.append({
                "usda_id": str(food.get("fdcId")),
                "name": food.get("description"),  # USDA calls it "description", we normalize to "name"
                "data_type": food.get("dataType"),
                "brand_owner": food.get("brandOwner") or food.get("brandName") or None
            })

        
        DATA_TYPE_PRIORITY = {
            "Survey (FNDDS)": 0,
            "Foundation": 1,
            "SR Legacy": 2,
            "Branded": 3,
        }
        results.sort(key=lambda f: DATA_TYPE_PRIORITY.get(f.get("data_type", ""), 4))
            
        return results

@app.get("/foods/{usda_id}", response_model=FoodResponse)
async def get_food_details(
    usda_id: str, 
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    food = await food_service.get_and_cache_food(db, usda_id)
    if not food:
        raise HTTPException(status_code=404, detail="Food item not found")
    return food

@app.post("/logs", response_model=FoodLogResponse)
def create_food_log(
    payload: LogCreate, 
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    saved_food = db.query(models.SavedFood).filter(models.SavedFood.id == payload.saved_food_id).first()
    if not saved_food:
        raise HTTPException(status_code=404, detail="Saved food not found")

    m = payload.quantity_g / 100.0
    log_date = payload.logged_date or date.today()

    new_log = models.FoodLogEntry(
        user_id=current_user.id,
        saved_food_id=saved_food.id,
        food_name_at_log=saved_food.name,
        quantity_g=payload.quantity_g,
        logged_date=log_date,
        meal_type=payload.meal_type,
        calories=round(saved_food.calories_per_100g * m, 2),
        protein_g=round(saved_food.protein_per_100g * m, 2),
        carbs_g=round(saved_food.carbs_per_100g * m, 2),
        fat_g=round(saved_food.fat_per_100g * m, 2),
        vitamin_c=round(saved_food.vitamin_c_per_100g * m, 2),
        vitamin_d=round(saved_food.vitamin_d_per_100g * m, 2),
        vitamin_a=round(saved_food.vitamin_a_per_100g * m, 2),
        vitamin_b12=round(saved_food.vitamin_b12_per_100g * m, 2),
        calcium=round(saved_food.calcium_per_100g * m, 2),
        iron=round(saved_food.iron_per_100g * m, 2),
        magnesium=round(saved_food.magnesium_per_100g * m, 2),
        zinc=round(saved_food.zinc_per_100g * m, 2),
    )

    db.add(new_log)
    db.commit()
    db.refresh(new_log)
    return new_log

@app.get("/logs/today", response_model=DailyLogSummary)
def get_today_logs(
    target_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    query_date = target_date or date.today()
    logs = db.query(models.FoodLogEntry).filter(
        models.FoodLogEntry.user_id == current_user.id,
        models.FoodLogEntry.logged_date == query_date
    ).all()

    return {
        "logged_date": query_date,
        "total_calories": round(sum(i.calories for i in logs), 2),
        "total_protein_g": round(sum(i.protein_g for i in logs), 2),
        "total_carbs_g": round(sum(i.carbs_g for i in logs), 2),
        "total_fat_g": round(sum(i.fat_g for i in logs), 2),
        "total_vitamin_c": round(sum(i.vitamin_c for i in logs), 2),
        "total_vitamin_d": round(sum(i.vitamin_d for i in logs), 2),
        "total_vitamin_a": round(sum(i.vitamin_a for i in logs), 2),
        "total_vitamin_b12": round(sum(i.vitamin_b12 for i in logs), 2),
        "total_calcium": round(sum(i.calcium for i in logs), 2),
        "total_iron": round(sum(i.iron for i in logs), 2),
        "total_magnesium": round(sum(i.magnesium for i in logs), 2),
        "total_zinc": round(sum(i.zinc for i in logs), 2),
        "entries": logs
    }

# --- AI Endpoints ---
@app.post("/me/explain-today", response_model=AIResponse)
def explain_today(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    targets = nutrition_service.calculate_bmr_tdee(user=current_user)
    if not targets:
        raise HTTPException(status_code=400, detail="Please complete profile first.")

    daily_summary = get_today_logs(db=db, current_user=current_user)
    gender = current_user.gender or "male"
    
    answer = llm_service.explain_daily_log(
        daily_summary=daily_summary, 
        targets=targets, 
        gender=gender
    )
    return {"answer": answer}

@app.post("/me/ask", response_model=AIResponse)
def ask_nutrition_question(
    payload: QuestionRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    targets = nutrition_service.calculate_bmr_tdee(user=current_user)
    if not targets:
        raise HTTPException(status_code=400, detail="Please complete profile first.")

    # Explicit 7-day range including today
    today = date.today()
    seven_days_ago = today - timedelta(days=6)
    
    recent_logs = db.query(models.FoodLogEntry).filter(
        models.FoodLogEntry.user_id == current_user.id,
        models.FoodLogEntry.logged_date >= seven_days_ago,
        models.FoodLogEntry.logged_date <= today
    ).order_by(models.FoodLogEntry.logged_date.desc()).all()

    profile_dict = {
        "gender": current_user.gender,
        "dob": current_user.dob,
        "weight_kg": current_user.weight_kg,
        "height_cm": current_user.height_cm,
        "goal": current_user.goal
    }

    answer = llm_service.answer_nutrition_question(
        question=payload.question,
        recent_logs=recent_logs,
        targets=targets,
        profile=profile_dict
    )
    return {"answer": answer}


@app.get("/", response_class=FileResponse)
def read_root():
    return FileResponse("static/index.html")

# Mount static files directory
app.mount("/static", StaticFiles(directory="static"), name="static")