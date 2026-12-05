import os
from pathlib import Path
import psycopg

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://ledger_user:ledger_password@localhost:5432/pos_ledger"
)

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

def get_connection() -> psycopg.Connection:
    return psycopg.connect(DATABASE_URL)

def init_db():
    sql=SCHEMA_PATH.read_text(encoding='utf-8')
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
        conn.commit()