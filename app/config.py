import os
from pathlib import Path

# Чтение .env если файл существует
env_file = Path(__file__).resolve().parent.parent / ".env"
if env_file.exists():
    with open(env_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, val = line.split("=", 1)
                os.environ.setdefault(key.strip(), val.strip())


class Settings:
    def __init__(self):
        self.app_port: int = int(os.environ.get("APP_PORT", 20003))
        self.db_host: str = os.environ.get("DB_HOST", "localhost")
        self.db_port: int = int(os.environ.get("DB_PORT", 21003))
        self.db_user: str = os.environ.get("DB_USER", "konstantin_simonov")
        self.db_password: str = os.environ.get("DB_PASSWORD", "secret123")
        self.db_name: str = os.environ.get("DB_NAME", "konstantin_simonov")
        self.db_schema: str = os.environ.get("DB_SCHEMA", "konstantin_simonov")

        self.database_url: str = os.environ.get(
            "DATABASE_URL",
            f"postgresql://{self.db_user}:{self.db_password}@{self.db_host}:{self.db_port}/{self.db_name}"
        )
        self.secret_key: str = os.environ.get("SECRET_KEY", "simonov_appointment_secret_key_2026")

        self.auth_user: str = os.environ.get("AUTH_USER", "konstantin_simonov")
        self.auth_pass: str = os.environ.get("AUTH_PASS", "secret123")


settings = Settings()
