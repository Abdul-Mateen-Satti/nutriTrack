 # main.py
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBearer , HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from jose import jwt, JWTError
from datetime import date
from typing import List, Optional

from app.core.database import engine, Base, get_db
from app.models import models
from app.services import auth_service , food_service , nutrition_service
from pydantic import BaseModel

# Create DB tables
Base.metadata.create_all(bind=engine)

app = FastAPI(title="NutriTrack API")

# security scheme tells FastAPI where to look for the token (Authorization header)
security_scheme = HTTPBearer()

# --- Pydantic Schemas ---
class UserCreate(BaseModel):
    email: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class UserResponse(BaseModel):
    id: int
    email: str
    dob: Optional[date] = None
    gender: Optional[str] = None
    weight_kg: Optional[float] = None
    height_cm: Optional[float] = None
    activity_level: Optional[str] = None
    goal: Optional[str] = None

    model_config = {"from_attributes": True}

class LoginRequest(BaseModel):
    email: str
    password: str

class FoodResponse(BaseModel):
    id: int
    usda_id: str
    name: str
    calories_per_100g: float
    protein_per_100g: float
    carbs_per_100g: float
    fat_per_100g: float

    model_config = {"from_attributes": True}

class TargetsResponse(BaseModel):
    age_used: int
    weight_used_kg: float
    height_used_cm: float
    gender_used: str
    bmr: float
    tdee: float
    target_calories: float

class LogCreate(BaseModel):
    saved_food_id: int
    quantity_g: float
    logged_date: Optional[date] = None
    meal_type: str  # breakfast, lunch, dinner, snack

class FoodLogResponse(BaseModel):
    id: int
    saved_food_id: int
    quantity_g: float
    logged_date: date
    meal_type: str
    calories: float
    protein_g: float
    carbs_g: float
    fat_g: float

    model_config = {"from_attributes": True}

class DailyLogSummary(BaseModel):
    logged_date: date
    total_calories: float
    total_protein_g: float
    total_carbs_g: float
    total_fat_g: float
    entries: List[FoodLogResponse]

class ProfileUpdate(BaseModel):
    dob: Optional[date] = None
    gender: Optional[str] = None
    weight_kg: Optional[float] = None
    height_cm: Optional[float] = None
    activity_level: Optional[str] = None
    goal: Optional[str] = None

# --- Auth Dependency ---
def get_current_user(
    auth: HTTPAuthorizationCredentials = Depends(security_scheme), 
    db: Session = Depends(get_db)
):
    token = auth.credentials  # Automatically extracts the token string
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


# --- Endpoints ---
@app.post("/signup", response_model=UserResponse)
def signup(user: UserCreate, db: Session = Depends(get_db)):
    # Check if user exists
    db_user = db.query(models.User).filter(models.User.email == user.email).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Hash password and save
    hashed_pwd = auth_service.get_password_hash(user.password)
    new_user = models.User(email=user.email, hashed_password=hashed_pwd)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


@app.post("/login", response_model=Token)
def login(credentials: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == credentials.email).first()
    if not user or not auth_service.verify_password(credentials.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    access_token = auth_service.create_access_token(data={"sub": user.email})
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/me", response_model=UserResponse)
def read_users_me(current_user: models.User = Depends(get_current_user)):
    # If the user makes it here, the JWT was valid
    return current_user

# --- Food Endpoints ---
@app.get("/foods/search")
async def search_foods(query: str, current_user: models.User = Depends(get_current_user)):
    """Search USDA database by keyword."""
    if not query:
        raise HTTPException(status_code=400, detail="Query string is required")
    return await food_service.search_usda_foods(query)

@app.get("/foods/{usda_id}", response_model=FoodResponse)
async def get_food_details(
    usda_id: str, 
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    """Retrieve food details. Serves from local cache or fetches & caches from USDA."""
    food = await food_service.get_and_cache_food(db, usda_id)
    if not food:
        raise HTTPException(status_code=404, detail="Food item not found")
    return food


# --- Food Logging Endpoints ---
@app.post("/logs", response_model=FoodLogResponse)
def create_food_log(
    payload: LogCreate, 
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    # Retrieve base food
    saved_food = db.query(models.SavedFood).filter(models.SavedFood.id == payload.saved_food_id).first()
    if not saved_food:
        raise HTTPException(status_code=404, detail="Saved food not found")

    # Compute macro snapshots scaled by quantity_g
    multiplier = payload.quantity_g / 100.0
    log_date = payload.logged_date or date.today()

    new_log = models.FoodLogEntry(
        user_id=current_user.id,
        saved_food_id=saved_food.id,
        food_name_at_log=saved_food.name,  # Added missing required field
        quantity_g=payload.quantity_g,
        logged_date=log_date,
        meal_type=payload.meal_type,
        calories=round(saved_food.calories_per_100g * multiplier, 2),
        protein_g=round(saved_food.protein_per_100g * multiplier, 2),
        carbs_g=round(saved_food.carbs_per_100g * multiplier, 2),
        fat_g=round(saved_food.fat_per_100g * multiplier, 2)
    )

    db.add(new_log)
    db.commit()
    db.refresh(new_log)
    return new_log

# --- Daily Log Summary Endpoint ---
@app.get("/logs/today", response_model=DailyLogSummary)
def get_today_logs(
    target_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    query_date = target_date or date.today()

    # User-scoped query
    logs = db.query(models.FoodLogEntry).filter(
        models.FoodLogEntry.user_id == current_user.id,
        models.FoodLogEntry.logged_date == query_date
    ).all()

    # Aggregate running totals on the fly
    total_cal = round(sum(item.calories for item in logs), 2)
    total_prot = round(sum(item.protein_g for item in logs), 2)
    total_carbs = round(sum(item.carbs_g for item in logs), 2)
    total_fat = round(sum(item.fat_g for item in logs), 2)

    return {
        "logged_date": query_date,
        "total_calories": total_cal,
        "total_protein_g": total_prot,
        "total_carbs_g": total_carbs,
        "total_fat_g": total_fat,
        "entries": logs
    }

# --- BMR/TDEE Target Endpoint ---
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
        raise HTTPException(
            status_code=400, 
            detail="Missing fields. Pass age, weight_kg, height_cm, and gender in query params."
        )
    return targets

# --- User Profile Endpoint ---
@app.patch("/me/profile", response_model=UserResponse)
def update_profile(
    payload: ProfileUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    """Update profile fields safely without overwriting missing fields."""
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(current_user, field, value)
    
    db.commit()
    db.refresh(current_user)
    return current_user