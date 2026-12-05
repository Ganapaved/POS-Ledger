from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.db import init_db,get_connection

@asynccontextmanager
async def lifespan(app):
    init_db()
    yield

app=FastAPI(title="Offline-First POS Ledger", lifespan=lifespan)

@app.get('/health')
def health():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
    return {"status":"ok"}