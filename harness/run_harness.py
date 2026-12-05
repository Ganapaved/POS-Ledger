import os
import uuid
import psycopg

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://ledger_user:ledger_password@localhost:5432/pos_ledger",
)


def check_invariants(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM gift_cards WHERE balance_minor < 0")
        assert cur.fetchone()[0] == 0, "Negative gift card balance detected"

        cur.execute("SELECT COUNT(*) FROM loyalty_accounts WHERE balance_points < 0")
        assert cur.fetchone()[0] == 0, "Negative loyalty balance detected"

        cur.execute(
            """
            SELECT COUNT(*)
            FROM store_day_totals
            WHERE net_sales_minor <> (gross_sales_minor - voids_minor - returns_minor)
            """
        )
        assert cur.fetchone()[0] == 0, "Net sales formula mismatch in store_day_totals"


def main() -> None:
    run_id = uuid.uuid4().hex[:8]
    with psycopg.connect(DATABASE_URL) as conn:
        check_invariants(conn)
        print(f"[harness:{run_id}] All database invariants passed.")


if __name__ == "__main__":
    main()