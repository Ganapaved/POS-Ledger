CREATE TABLE IF NOT EXISTS events (
    event_id            TEXT PRIMARY KEY,
    store_id            TEXT NOT NULL,
    terminal_id         TEXT NOT NULL,
    event_type          TEXT NOT NULL CHECK (
                            event_type IN (
                                'sale',
                                'return',
                                'void',
                                'giftcard_redeem',
                                'loyalty_earn',
                                'loyalty_burn'
                            )
                        ),
    reference_event_id  TEXT,
    card_id             TEXT,
    account_id          TEXT,
    is_offline          BOOLEAN NOT NULL DEFAULT FALSE,
    amount_minor        BIGINT NOT NULL DEFAULT 0,
    loyalty_points      BIGINT NOT NULL DEFAULT 0,
    occurred_at         TIMESTAMPTZ NOT NULL,
    received_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    payload             JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_events_store_occurred
    ON events (store_id, occurred_at);

CREATE INDEX IF NOT EXISTS idx_events_ref_event
    ON events (reference_event_id)
    WHERE reference_event_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS pending_returns (
    return_event_id     TEXT PRIMARY KEY REFERENCES events(event_id) ON DELETE CASCADE,
    reference_sale_id   TEXT NOT NULL,
    store_id            TEXT NOT NULL,
    amount_minor        BIGINT NOT NULL,
    occurred_at         TIMESTAMPTZ NOT NULL,
    parked_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at         TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_pending_returns_sale
    ON pending_returns (reference_sale_id)
    WHERE resolved_at IS NULL;

CREATE TABLE IF NOT EXISTS store_day_totals (
    store_id            TEXT NOT NULL,
    business_date       DATE NOT NULL,
    gross_sales_minor   BIGINT NOT NULL DEFAULT 0,
    voids_minor         BIGINT NOT NULL DEFAULT 0,
    returns_minor       BIGINT NOT NULL DEFAULT 0,
    net_sales_minor     BIGINT NOT NULL DEFAULT 0,
    is_closed           BOOLEAN NOT NULL DEFAULT FALSE,
    closed_at           TIMESTAMPTZ,
    PRIMARY KEY (store_id, business_date)
);

CREATE TABLE IF NOT EXISTS day_adjustments (
    adjustment_id           BIGSERIAL PRIMARY KEY,
    store_id                TEXT NOT NULL,
    original_business_date  DATE NOT NULL,
    effective_business_date DATE NOT NULL,
    trigger_event_id        TEXT NOT NULL REFERENCES events(event_id),
    delta_minor             BIGINT NOT NULL,
    reason                  TEXT NOT NULL,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS gift_cards (
    card_id                 TEXT PRIMARY KEY,
    balance_minor           BIGINT NOT NULL CHECK (balance_minor >= 0),
    offline_limit_minor     BIGINT NOT NULL CHECK (offline_limit_minor >= 0),
    offline_spent_minor     BIGINT NOT NULL DEFAULT 0 CHECK (offline_spent_minor >= 0),
    overspend_flagged       BOOLEAN NOT NULL DEFAULT FALSE,
    overspend_minor         BIGINT NOT NULL DEFAULT 0 CHECK (overspend_minor >= 0),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS loyalty_accounts (
    account_id              TEXT PRIMARY KEY,
    earned_points           BIGINT NOT NULL DEFAULT 0 CHECK (earned_points >= 0),
    burned_points           BIGINT NOT NULL DEFAULT 0 CHECK (burned_points >= 0),
    balance_points          BIGINT GENERATED ALWAYS AS (earned_points - burned_points) STORED,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);