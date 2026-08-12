# app/models/models.py
from sqlalchemy import Column, Integer, String, Float, ForeignKey, Date, DateTime
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from app.core.database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Stats for BMR/TDEE calculation
    dob = Column(Date, nullable=True) 
    gender = Column(String, nullable=True)
    weight_kg = Column(Float, nullable=True)
    height_cm = Column(Float, nullable=True)
    activity_level = Column(String, nullable=True) 
    goal = Column(String, nullable=True, default="maintenance")  # "weight_loss" | "maintenance" | "weight_gain"

    # Relationships
    logs = relationship("FoodLogEntry", back_populates="user")

class SavedFood(Base):
    __tablename__ = "saved_foods"

    id = Column(Integer, primary_key=True, index=True)
    usda_id = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    
    # Standardized to per 100g
    calories_per_100g = Column(Float, nullable=False)
    protein_per_100g = Column(Float, nullable=False)
    carbs_per_100g = Column(Float, nullable=False)
    fat_per_100g = Column(Float, nullable=False)

    logs = relationship("FoodLogEntry", back_populates="food")

class FoodLogEntry(Base):
    __tablename__ = "food_log_entries"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Traceability back to the cache
    saved_food_id = Column(Integer, ForeignKey("saved_foods.id"), nullable=False)
    
    quantity_g = Column(Float, nullable=False)
    logged_date = Column(Date, nullable=False)
    meal_type = Column(String, nullable=True) # e.g., Breakfast, Lunch
    
    # --- The Snapshot ---
    # We will copy the food name so if the cache is ever purged, history survives.
    food_name_at_log = Column(String, nullable=False) 
    
    # Calculated totals for the specific quantity_g logged, frozen in time.
    calories = Column(Float, nullable=False)
    protein_g = Column(Float, nullable=False)
    carbs_g = Column(Float, nullable=False)
    fat_g = Column(Float, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    user = relationship("User", back_populates="logs")
    food = relationship("SavedFood", back_populates="logs")