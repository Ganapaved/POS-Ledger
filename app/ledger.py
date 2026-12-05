import hashlib
import json
from datetime import date, datetime, timezone
from typing import Any
from fastapi import HTTPException
import psycopg
from app.config import to_business_date


def _ensure_store_day_row(
    cur: psycopg.Cursor[Any], store_id: str, biz_date: date
) -> dict[str, Any]:
    cur.execute(
        """
        INSERT INTO store_day_totals (store_id, business_date)
        VALUES (%s, %s)
        ON CONFLICT (store_id, business_date) DO NOTHING
        """,
        (store_id, biz_date),
    )
    cur.execute(
        """
        SELECT store_id, business_date, gross_sales_minor, voids_minor,
               returns_minor, net_sales_minor, is_closed, closed_at
        FROM store_day_totals
        WHERE store_id = %s AND business_date = %s
        FOR UPDATE
        """,
        (store_id, biz_date),
    )
    row = cur.fetchone()
    if row is None:
        raise RuntimeError(
            f"Failed to load or create store_day_totals for {store_id} on {biz_date}"
        )
    return {
        "store_id": row[0],
        "business_date": row[1],
        "gross_sales_minor": row[2],
        "voids_minor": row[3],
        "returns_minor": row[4],
        "net_sales_minor": row[5],
        "is_closed": row[6],
        "closed_at": row[7],
    }


def _apply_sales_delta(
    cur: psycopg.Cursor[Any],
    store_id: str,
    event_id: str,
    event_type: str,
    amount_minor: int,
    occurred_at: datetime,
    received_at: datetime,
) -> int:
    if event_type not in ("sale", "void", "return"):
        return 0

    orig_date = to_business_date(occurred_at)
    effective_date = to_business_date(received_at)
    day_row = _ensure_store_day_row(cur, store_id, orig_date)

    if event_type == "sale":
        gross_delta, void_delta, ret_delta, net_delta = amount_minor, 0, 0, amount_minor
    elif event_type == "void":
        gross_delta, void_delta, ret_delta, net_delta = 0, amount_minor, 0, -amount_minor
    else:  # return
        gross_delta, void_delta, ret_delta, net_delta = 0, 0, amount_minor, -amount_minor

    if not day_row["is_closed"]:
        cur.execute(
            """
            UPDATE store_day_totals
            SET gross_sales_minor = gross_sales_minor + %s,
                voids_minor       = voids_minor + %s,
                returns_minor     = returns_minor + %s,
                net_sales_minor   = net_sales_minor + %s
            WHERE store_id = %s AND business_date = %s
            """,
            (gross_delta, void_delta, ret_delta, net_delta, store_id, orig_date),
        )
        return 0

    _ensure_store_day_row(cur, store_id, effective_date)
    cur.execute(
        """
        INSERT INTO day_adjustments (
            store_id, original_business_date, effective_business_date,
            trigger_event_id, delta_minor, reason
        )
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            store_id,
            orig_date,
            effective_date,
            event_id,
            net_delta,
            f"late_{event_type}_after_day_close",
        ),
    )
    return 1


def ingest_batch(conn: psycopg.Connection[Any], events: list[Any]) -> dict[str, int]:
    accepted = 0
    duplicates = 0
    orphan_returns_parked = 0
    adjustments_created = 0
    now_utc = datetime.now(timezone.utc)

    try:
        with conn.cursor() as cur:
            for ev in events:
                cur.execute(
                    """
                    INSERT INTO events (
                        event_id, store_id, terminal_id, event_type,
                        reference_event_id, card_id, account_id, is_offline,
                        amount_minor, loyalty_points, occurred_at, received_at, payload
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                    ON CONFLICT (event_id) DO NOTHING
                    RETURNING event_id
                    """,
                    (
                        ev.event_id,
                        ev.store_id,
                        ev.terminal_id,
                        ev.event_type,
                        ev.reference_event_id,
                        ev.card_id,
                        ev.account_id,
                        ev.is_offline,
                        ev.amount_minor,
                        ev.loyalty_points,
                        ev.occurred_at,
                        now_utc,
                        json.dumps(ev.payload or {}),
                    ),
                )
                inserted = cur.fetchone()
                if inserted is None:
                    duplicates += 1
                    continue

                accepted += 1

                if ev.event_type == "return" and ev.reference_event_id:
                    cur.execute(
                        "SELECT 1 FROM events WHERE event_id = %s AND event_type = 'sale'",
                        (ev.reference_event_id,),
                    )
                    if cur.fetchone() is None:
                        cur.execute(
                            """
                            INSERT INTO pending_returns (
                                return_event_id, reference_sale_id, store_id, amount_minor, occurred_at
                            )
                            VALUES (%s, %s, %s, %s, %s)
                            ON CONFLICT (return_event_id) DO NOTHING
                            """,
                            (
                                ev.event_id,
                                ev.reference_event_id,
                                ev.store_id,
                                ev.amount_minor,
                                ev.occurred_at,
                            ),
                        )
                        orphan_returns_parked += 1

                if ev.event_type == "sale":
                    cur.execute(
                        """
                        UPDATE pending_returns
                        SET resolved_at = NOW()
                        WHERE reference_sale_id = %s AND resolved_at IS NULL
                        """,
                        (ev.event_id,),
                    )

                adjustments_created += _apply_sales_delta(
                    cur=cur,
                    store_id=ev.store_id,
                    event_id=ev.event_id,
                    event_type=ev.event_type,
                    amount_minor=ev.amount_minor,
                    occurred_at=ev.occurred_at,
                    received_at=now_utc,
                )

    except psycopg.Error as exc:
        conn.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"Database rejected batch: {exc.pgerror or str(exc)}",
        ) from exc

    return {
        "accepted": accepted,
        "duplicates": duplicates,
        "orphan_returns_parked": orphan_returns_parked,
        "adjustments_created": adjustments_created,
    }


def close_business_day(
    conn: psycopg.Connection[Any], store_id: str, business_date: date
) -> dict[str, Any]:
    try:
        with conn.cursor() as cur:
            _ensure_store_day_row(cur, store_id, business_date)
            cur.execute(
                """
                UPDATE store_day_totals
                SET is_closed = TRUE,
                    closed_at = COALESCE(closed_at, NOW())
                WHERE store_id = %s AND business_date = %s
                RETURNING store_id, business_date, net_sales_minor, is_closed, closed_at
                """,
                (store_id, business_date),
            )
            row = cur.fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Store day record not found")
    except psycopg.Error as exc:
        conn.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"Database error closing day: {exc.pgerror or str(exc)}",
        ) from exc

    return {
        "store_id": row[0],
        "business_date": row[1].isoformat(),
        "net_sales_minor": row[2],
        "is_closed": row[3],
        "closed_at": row[4].isoformat() if row[4] else None,
    }


def rebuild_read_models(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT store_id, business_date, is_closed, closed_at
                FROM store_day_totals
                """
            )
            preserved_close = {(r[0], r[1]): (r[2], r[3]) for r in cur.fetchall()}

            cur.execute("TRUNCATE TABLE store_day_totals")

            cur.execute(
                """
                SELECT event_id, store_id, event_type, amount_minor, occurred_at
                FROM events
                WHERE event_type IN ('sale', 'void', 'return')
                ORDER BY store_id ASC, occurred_at ASC, event_id ASC
                """
            )
            raw_rows = cur.fetchall()

            rebuilt: dict[tuple[str, date], list[int]] = {}
            for _, store_id, event_type, amount_minor, occurred_at in raw_rows:
                bdate = to_business_date(occurred_at)
                key = (store_id, bdate)
                if key not in rebuilt:
                    rebuilt[key] = [0, 0, 0, 0]
                if event_type == "sale":
                    rebuilt[key][0] += amount_minor
                    rebuilt[key][3] += amount_minor
                elif event_type == "void":
                    rebuilt[key][1] += amount_minor
                    rebuilt[key][3] -= amount_minor
                elif event_type == "return":
                    rebuilt[key][2] += amount_minor
                    rebuilt[key][3] -= amount_minor

            for store_id, bdate in sorted(rebuilt.keys()):
                gross, voids, returns, net = rebuilt[(store_id, bdate)]
                is_closed, closed_at = preserved_close.get((store_id, bdate), (False, None))
                cur.execute(
                    """
                    INSERT INTO store_day_totals (
                        store_id, business_date, gross_sales_minor, voids_minor,
                        returns_minor, net_sales_minor, is_closed, closed_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (store_id, bdate, gross, voids, returns, net, is_closed, closed_at),
                )

            cur.execute(
                """
                SELECT store_id, business_date::text, gross_sales_minor, voids_minor,
                       returns_minor, net_sales_minor, is_closed
                FROM store_day_totals
                ORDER BY store_id ASC, business_date ASC
                """
            )
            canonical_rows = [
                {
                    "store_id": r[0],
                    "business_date": r[1],
                    "gross_sales_minor": r[2],
                    "voids_minor": r[3],
                    "returns_minor": r[4],
                    "net_sales_minor": r[5],
                    "is_closed": r[6],
                }
                for r in cur.fetchall()
            ]
    except psycopg.Error as exc:
        conn.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"Database error during rebuild: {exc.pgerror or str(exc)}",
        ) from exc

    digest = hashlib.sha256(
        json.dumps(canonical_rows, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    return {
        "rebuilt_store_days": len(canonical_rows),
        "sha256": digest,
    }