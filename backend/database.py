
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv


# Load the .env file located in this backend folder.
load_dotenv(Path(__file__).with_name(".env"))

DATABASE_URL = os.getenv("DATABASE_URL")


def get_db():
    """Create and return a PostgreSQL database connection."""

    if not DATABASE_URL:
        raise RuntimeError(
            "DATABASE_URL is missing. Check your backend/.env file."
        )

    return psycopg.connect(
        DATABASE_URL,
        row_factory=dict_row,
        connect_timeout=10
    )
