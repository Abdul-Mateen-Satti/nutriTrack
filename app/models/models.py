from sqlalchemy import Column, Integer, String, Float, Date, ForeignKey
from app.core.database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    username = Column(String, nullable=True)
    hashed_password = Column(String, nullable=False)
    dob = Column(Date, nullable=True)
    gender = Column(String, nullable=True)
    weight_kg = Column(Float, nullable=True)
    height_cm = Column(Float, nullable=True)
    activity_level = Column(String, nullable=True, default="sedentary")
    goal = Column(String, nullable=True, default="maintenance")

class SavedFood(Base):
    __tablename__ = "saved_foods"

    id = Column(Integer, primary_key=True, index=True)
    usda_id = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    
    # Macros per 100g
    calories_per_100g = Column(Float, nullable=False)
    protein_per_100g = Column(Float, nullable=False)
    carbs_per_100g = Column(Float, nullable=False)
    fat_per_100g = Column(Float, nullable=False)

    # Micronutrients per 100g
    vitamin_c_per_100g = Column(Float, default=0.0)
    vitamin_d_per_100g = Column(Float, default=0.0)
    vitamin_a_per_100g = Column(Float, default=0.0)
    vitamin_b12_per_100g = Column(Float, default=0.0)
    calcium_per_100g = Column(Float, default=0.0)
    iron_per_100g = Column(Float, default=0.0)
    magnesium_per_100g = Column(Float, default=0.0)
    zinc_per_100g = Column(Float, default=0.0)

class FoodLogEntry(Base):
    __tablename__ = "food_log_entries"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    saved_food_id = Column(Integer, ForeignKey("saved_foods.id"), nullable=False)
    food_name_at_log = Column(String, nullable=False)
    quantity_g = Column(Float, nullable=False)
    logged_date = Column(Date, nullable=False)
    meal_type = Column(String, nullable=False)

    # Macro snapshots
    calories = Column(Float, nullable=False)
    protein_g = Column(Float, nullable=False)
    carbs_g = Column(Float, nullable=False)
    fat_g = Column(Float, nullable=False)

    # Micronutrient snapshots
    vitamin_c = Column(Float, default=0.0)
    vitamin_d = Column(Float, default=0.0)
    vitamin_a = Column(Float, default=0.0)
    vitamin_b12 = Column(Float, default=0.0)
    calcium = Column(Float, default=0.0)
    iron = Column(Float, default=0.0)
    magnesium = Column(Float, default=0.0)
    zinc = Column(Float, default=0.0)