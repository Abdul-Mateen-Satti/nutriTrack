#app/core/config.py
import os 
from dotenv import load_dotenv

load_dotenv()  # Load environment variables from .env file

class Settings:
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY")
    USDA_API_KEY: str = os.getenv("USDA_API_KEY")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7
    BASE_URL: str = os.getenv("BASE_URL", "https://api.nal.usda.gov/fdc/v1")  # fine to default — not secret, not dangerous
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY")  # fine to default
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./nutritrack.db")
    
    def __post_init__(self):
        pass  # placeholder, see below

settings = Settings()

if not settings.JWT_SECRET_KEY:
    raise RuntimeError("JWT_SECRET_KEY is missing from .env — refusing to start with an insecure default.")
if not settings.USDA_API_KEY:
    raise RuntimeError("USDA_API_KEY is missing from .env — food lookups will fail without it.")
if not settings.GROQ_API_KEY:
    raise RuntimeError("GROQ_API_KEY is missing from .env — AI functionality will fail without it.")