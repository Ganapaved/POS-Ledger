from fastapi.testclient import TestClient
from app.main import app
import uuid
client = TestClient(app)


def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_idempotency_and_orphan_return_resolution():
    suffix=uuid.uuid4().hex[:8]
    ret_id=f"t_ret_{suffix}"
    sale_id=f"t_sale_{suffix}"
    batch = {
        "events": [
            {
                "event_id": ret_id,
                "store_id": "st_test",
                "terminal_id": "pos_1",
                "event_type": "return",
                "reference_event_id": sale_id,
                "amount_minor": 3000,
                "occurred_at": "2026-12-05T06:00:00Z",
            }
        ]
    }
    r1 = client.post("/v1/events/batch", json=batch)
    assert r1.status_code == 200
    assert r1.json()["accepted"] == 1
    assert r1.json()["orphan_returns_parked"] == 1

    r2 = client.post("/v1/events/batch", json=batch)
    assert r2.status_code == 200
    assert r2.json()["accepted"] == 0
    assert r2.json()["duplicates"] == 1

    sale_batch = {
        "events": [
            {
                "event_id": sale_id,
                "store_id": "st_test",
                "terminal_id": "pos_1",
                "event_type": "sale",
                "amount_minor": 10000,
                "occurred_at": "2026-12-05T05:00:00Z",
            }
        ]
    }
    r3 = client.post("/v1/events/batch", json=sale_batch)
    assert r3.status_code == 200
    assert r3.json()["accepted"] == 1


def test_giftcard_offline_cap_and_loyalty_convergence():
    events = {
        "events": [
            {
                "event_id": "t_gc_1",
                "store_id": "st_test",
                "terminal_id": "pos_1",
                "event_type": "giftcard_redeem",
                "card_id": "gc_test_1",
                "is_offline": True,
                "amount_minor": 4000,
                "occurred_at": "2026-12-05T07:00:00Z",
                "payload": {"initial_balance_minor": 10000, "offline_limit_minor": 2500},
            },
            {
                "event_id": "t_loy_1",
                "store_id": "st_test",
                "terminal_id": "pos_1",
                "event_type": "loyalty_earn",
                "account_id": "acc_test_1",
                "loyalty_points": 500,
                "occurred_at": "2026-12-05T07:01:00Z",
            },
            {
                "event_id": "t_loy_2",
                "store_id": "st_test",
                "terminal_id": "pos_1",
                "event_type": "loyalty_burn",
                "account_id": "acc_test_1",
                "loyalty_points": 200,
                "occurred_at": "2026-12-05T07:02:00Z",
            },
        ]
    }
    res = client.post("/v1/events/batch", json=events)
    assert res.status_code == 200

    gc = client.get("/v1/giftcards/gc_test_1").json()
    assert gc["overspend_flagged"] is True
    assert gc["overspend_minor"] == 1500
    assert gc["balance_minor"] == 6000

    loy = client.get("/v1/loyalty/acc_test_1").json()
    assert loy["earned_points"] == 500
    assert loy["burned_points"] == 200
    assert loy["balance_points"] == 300


def test_rebuild_sha256_determinism():
    h1 = client.post("/v1/rebuild").json()["sha256"]
    h2 = client.post("/v1/rebuild").json()["sha256"]
    assert h1 == h2