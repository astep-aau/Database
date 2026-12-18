import csv
import io
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL


def get_engine():
    load_dotenv()
    url = os.getenv("DATABASE_URL") or URL.create(
        "postgresql+psycopg2",
        username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host=os.environ["POSTGRES_HOST"],
        database=os.environ["POSTGRES_DB"],
    )
    return create_engine(url)


def insert_rows(cursor, query, rows):
    """Send one batch of rows to PostgreSQL using COPY."""
    file = io.StringIO()
    csv.writer(file, lineterminator="\n").writerows(rows)
    file.seek(0)
    cursor.copy_expert(query, file)
