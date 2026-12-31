"""Database settings. Secrets live in a .env file (never in code, never committed).

The .env file is looked for in the current folder first, then walking up from this
file's folder to the repository root. That way the app finds the same .env whether
it is started from the repo root, from src/, or from somewhere else entirely —
restarting VS Code or opening a fresh terminal cannot lose it.
"""
import os
from pathlib import Path

from dotenv import load_dotenv


def _load_env() -> None:
    load_dotenv()  # .env in/above the current working directory, if any
    for parent in Path(__file__).resolve().parents:
        candidate = parent / ".env"
        if candidate.is_file():
            # override=False: real environment variables and a cwd .env win.
            load_dotenv(candidate, override=False)
            return


_load_env()


def database_url() -> str:
    """DATABASE_URL if set, otherwise built from DB_USER / DB_PASSWORD / DB_HOST / DB_PORT / DB_NAME."""
    url = os.getenv("DATABASE_URL")
    if url:
        return url
    user = os.getenv("DB_USER", "postgres")
    password = os.getenv("DB_PASSWORD", "")
    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "5432")
    name = os.getenv("DB_NAME", "rijalmap_db")
    auth = f"{user}:{password}" if password else user
    return f"postgresql+psycopg2://{auth}@{host}:{port}/{name}"
