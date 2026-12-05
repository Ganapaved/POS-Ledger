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



@app.get("/v1/giftcards/{card_id}")
def get_giftcard(card_id: str):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT card_id, balance_minor, offline_limit_minor,
                       offline_spent_minor, overspend_flagged, overspend_minor, updated_at
                FROM gift_cards
                WHERE card_id = %s
                """,
                (card_id,),
            )
            row = cur.fetchone()
    if row is None:
        return {"card_id": card_id, "found": False}
    return {
        "card_id": row[0],
        "balance_minor": row[1],
        "offline_limit_minor": row[2],
        "offline_spent_minor": row[3],
        "overspend_flagged": row[4],
        "overspend_minor": row[5],
        "updated_at": row[6].isoformat() if row[6] else None,
        "found": True,
    }


@app.get("/v1/loyalty/{account_id}")
def get_loyalty(account_id: str):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT account_id, earned_points, burned_points, balance_points, updated_at
                FROM loyalty_accounts
                WHERE account_id = %s
                """,
                (account_id,),
            )
            row = cur.fetchone()
    if row is None:
        return {"account_id": account_id, "found": False}
    return {
        "account_id": row[0],
        "earned_points": row[1],
        "burned_points": row[2],
        "balance_points": row[3],
        "updated_at": row[4].isoformat() if row[4] else None,
        "found": True,
    }