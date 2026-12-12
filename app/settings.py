import os

from sqlalchemy import URL


def database_url() -> str | URL | None:
    if url := os.getenv("DATABASE_URL"):
        return url
    if host := os.getenv("POSTGRES_HOST"):
        return URL.create(
            "postgresql+psycopg",
            username=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            host=host,
            port=int(os.environ["POSTGRES_PORT"]),
            database=os.environ["POSTGRES_DB"],
        )
    return None
