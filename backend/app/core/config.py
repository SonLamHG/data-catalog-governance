from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5433/ai20k"

    # JWT
    JWT_SECRET: str = "change_me_in_production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440  # 24 hours

    # Google OAuth
    GOOGLE_CLIENT_ID: str = ""

    # OpenAI
    OPENAI_API_KEY: str = ""

    # App
    API_PREFIX: str = "/api/v1"
    DEBUG: bool = True
    ALLOWED_ORIGINS: str = "*"

    # Async background jobs (Phase 3)
    # Default: in-process eager mode — calling task.delay() runs synchronously,
    # no broker needed. Production sets REDIS_URL + CELERY_TASK_ALWAYS_EAGER=False
    # to dispatch to a real Celery worker.
    REDIS_URL: str = ""
    CELERY_TASK_ALWAYS_EAGER: bool = True

    model_config = {"env_file": ["../.env", ".env"], "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()
