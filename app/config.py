import os

from dotenv import load_dotenv

load_dotenv()


def _default_database_url() -> str:
    if os.getenv("DATABASE_URL"):
        return os.getenv("DATABASE_URL")
    if os.getenv("VERCEL"):
        return "sqlite:////tmp/stellar_api.db"
    return "sqlite:///stellar_api.db"


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "change-this-secret-key")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "change-this-jwt-secret-at-least-32-chars")
    JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
    JWT_ACCESS_EXPIRES_MINUTES = int(os.getenv("JWT_ACCESS_EXPIRES_MINUTES", "15"))
    JWT_REFRESH_EXPIRES_DAYS = int(os.getenv("JWT_REFRESH_EXPIRES_DAYS", "7"))

    SQLALCHEMY_DATABASE_URI = _default_database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    RAWG_BASE_URL = os.getenv("RAWG_BASE_URL", "https://api.rawg.io/api")
    RAWG_API_KEY = os.getenv("RAWG_API_KEY", "")

    AUTH_COOKIE_SAMESITE = os.getenv(
        "AUTH_COOKIE_SAMESITE",
        "None" if os.getenv("VERCEL") else "Lax",
    )
    AUTH_COOKIE_SECURE = os.getenv(
        "AUTH_COOKIE_SECURE",
        "true" if os.getenv("VERCEL") else "false",
    ).lower() == "true"

    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
    ]
