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
    # Optional OpenAI-compatible API base URL (e.g. for proxy, enterprise or local LLM)
    # Example: https://api.openai.com/v1 or a vendor-compatible endpoint
    OPENAI_API_BASE_URL: str = ""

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

    # Auto-fire scoring jobs on dataset register (Phase 8 — auto-scoring)
    # readiness is always fired (free, push-down SQL).
    # classify is gated: needs OPENAI_API_KEY AND this flag = True.
    # Skip-recent gate: if a fresh result exists within N hours, skip the fire.
    AUTO_ASSESS_ON_REGISTER: bool = True
    AUTO_CLASSIFY_ON_REGISTER: bool = True
    AUTO_SCORE_SKIP_HOURS: int = 24

    # Secret store for DSN encryption (Phase 4)
    # `local` (default): plaintext-with-prefix in DB. Suits dev/tests.
    # `fernet`: symmetric AES-128-CBC + HMAC; needs FERNET_KEY (32-byte url-safe
    #          base64). Generate one: `python -c "from cryptography.fernet import
    #          Fernet; print(Fernet.generate_key().decode())"`. Suitable for prod
    #          when a full secrets manager is overkill.
    SECRET_STORE_BACKEND: str = "local"
    FERNET_KEY: str = ""

    # CSV upload storage (Phase 6 — CSV connector)
    # Directory where uploaded CSVs are persisted. Connectors read from here on
    # every readiness scan, so the path must be stable across worker restarts.
    # In production point at a mounted volume / S3FS mount.
    CSV_UPLOAD_DIR: str = "data_uploads"
    # Hard cap on individual upload size. CSV connector streams everything so
    # memory isn't the constraint — the cap is for catalog-storage cost + UX.
    CSV_UPLOAD_MAX_BYTES: int = 50 * 1024 * 1024  # 50 MB

    # Demo warehouse (separate PG cluster) — used by `scripts/seed_warehouse.py`
    # and stored as the DSN inside `dataset_source_connections` for seeded
    # demo datasets. Default points at the docker-compose `warehouse` service
    # (profile=warehouse), accessible from the host on 5434.
    WAREHOUSE_URL: str = (
        "postgresql+psycopg://postgres:postgres@localhost:5434/warehouse"
    )
    # The DSN that gets stored in catalog (i.e. what the connector resolves
    # later) uses a least-privilege read-only user. Seed script provisions it.
    WAREHOUSE_READONLY_URL: str = (
        "postgresql+psycopg://wh_reader:demo_pw@localhost:5434/warehouse"
    )

    model_config = {"env_file": ["../.env", ".env"], "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()
