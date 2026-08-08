import os 
from dotenv import load_dotenv


load_dotenv()  # Load environment variables from .env file
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")