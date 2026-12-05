from contextlib import asynccontextmanager
from datetime import date
from fastapi import FastAPI
from app.db import init_db, get_connection
from app.models import BatchIngestRequest, BatchIngestResponse
from app.ledger import ingest_batch, close_business_day, rebuild_read_models


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Offline-First POS Ledger", lifespan=lifespan)


@app.get("/health")
def health():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
    return {"status": "ok"}


@app.post("/v1/events/batch", response_model=BatchIngestResponse)
def post_events_batch(req: BatchIngestRequest):
    with get_connection() as conn:
        result = ingest_batch(conn, req.events)
        conn.commit()
    return BatchIngestResponse(**result)


@app.post("/v1/days/{store_id}/{business_date}/close")
def post_close_day(store_id: str, business_date: date):
    with get_connection() as conn:
        result = close_business_day(conn, store_id, business_date)
        conn.commit()
    return result


@app.post("/v1/rebuild")
def post_rebuild():
    with get_connection() as conn:
        result = rebuild_read_models(conn)
        conn.commit()
    return result