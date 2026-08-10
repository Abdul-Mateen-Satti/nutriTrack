 # main.py
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBearer , HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from jose import jwt, JWTError

from app.core.database import engine, Base, get_db
from app.models import models
from app.services import auth_service , food_service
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